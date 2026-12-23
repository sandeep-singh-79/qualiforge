"""Phase 2.1 Performance Worker: k6 Profiles (Smoke/Load/Stress/Soak) & Multi-Metric SLA Gate."""
from __future__ import annotations

import math
from pathlib import Path
import time
from typing import Any, Literal

from packages.core.contracts import PerformanceEndpointMetric, PerformanceReport
from packages.core.safety import validate_target_url
from packages.nfr.http_client import open_target_client

PerfProfile = Literal["smoke", "load", "stress", "soak"]

PROFILE_STAGES: dict[PerfProfile, str] = {
    "smoke": "[{ duration: '15s', target: 5 }]",
    "load": "[{ duration: '1m', target: 25 }, { duration: '3m', target: 50 }, { duration: '1m', target: 0 }]",
    "stress": "[{ duration: '1m', target: 50 }, { duration: '2m', target: 150 }, { duration: '2m', target: 200 }, { duration: '1m', target: 0 }]",
    "soak": "[{ duration: '2m', target: 30 }, { duration: '2h', target: 30 }, { duration: '2m', target: 0 }]",
}


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = max(0, min(len(sorted_vals) - 1, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 2)


def generate_k6_script(
    target_url: str,
    endpoints: list[str],
    out_path: Path,
    profile: PerfProfile = "smoke",
    soak_duration_minutes: int = 120,
    p50_budget_ms: float | None = None,
    p90_budget_ms: float | None = None,
    p95_budget_ms: float = 250.0,
    p99_budget_ms: float | None = None,
    max_error_rate_pct: float = 1.0,
) -> str:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if profile == "soak":
        stages = f"[{{ duration: '2m', target: 30 }}, {{ duration: '{soak_duration_minutes}m', target: 30 }}, {{ duration: '2m', target: 0 }}]"
    else:
        stages = PROFILE_STAGES.get(profile, PROFILE_STAGES["smoke"])
    err_rate_frac = round(max_error_rate_pct / 100.0, 4)
    dur_thresh = [f"'p(95)<{p95_budget_ms}'"]
    if p50_budget_ms:
        dur_thresh.insert(0, f"'p(50)<{p50_budget_ms}'")
    if p90_budget_ms:
        dur_thresh.append(f"'p(90)<{p90_budget_ms}'")
    if p99_budget_ms:
        dur_thresh.append(f"'p(99)<{p99_budget_ms}'")
    checks = "\n".join(
        f'  const r_{i} = http.get(`${{BASE_URL}}{ep}`);\n  check(r_{i}, {{ "{ep} status < 400": (r) => r.status < 400 }});'
        for i, ep in enumerate(endpoints)
    )
    script = (
        "import http from 'k6/http';\n"
        "import { check, sleep } from 'k6';\n\n"
        f"// Profile: {profile}\n"
        "export const options = {\n"
        f"  stages: {stages},\n"
        f"  thresholds: {{ http_req_duration: [{', '.join(dur_thresh)}], http_req_failed: ['rate<{err_rate_frac}'] }},\n"
        "};\n\n"
        f"const BASE_URL = '{target_url.rstrip('/')}';\n\n"
        "export default function () {\n"
        f"{checks}\n"
        "  sleep(0.2);\n"
        "}\n"
    )
    out_path.write_text(script, encoding="utf-8")
    return script


def generate_locust_script(
    target_url: str,
    endpoints: list[str],
    out_path: Path,
) -> str:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tasks = "\n".join(
        f"    @task\n    def hit_{idx}(self):\n        self.client.get({ep!r})\n"
        for idx, ep in enumerate(endpoints)
    ) or "    @task\n    def hit_root(self):\n        self.client.get('/')\n"
    script = (
        "from locust import HttpUser, between, task\n\n"
        "class QAPipelineUser(HttpUser):\n"
        "    wait_time = between(0.1, 0.3)\n"
        f"    host = {target_url.rstrip('/')!r}\n\n"
        f"{tasks}\n"
    )
    out_path.write_text(script, encoding="utf-8")
    return script


def har_to_k6_script(
    har_data: dict[str, Any],
    target_url: str,
    out_path: Path,
    p95_budget_ms: float = 250.0,
) -> str:
    """Convert recorded HAR entries into a multi-step k6 load script with safe JS escaping."""
    import json
    from urllib.parse import urlparse

    entries = (har_data.get("log") or {}).get("entries") or []
    steps: list[str] = []
    for idx, entry in enumerate(entries[:25]):
        req = entry.get("request") or {}
        method = str(req.get("method", "GET")).upper()
        raw_url = str(req.get("url", "/"))
        parsed = urlparse(raw_url)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        if method in {"GET", "POST", "PUT", "DELETE", "PATCH"}:
            steps.append(
                f"  const r_{idx} = http.request({json.dumps(method)}, BASE_URL + {json.dumps(path)});\n"
                f"  check(r_{idx}, {{ {json.dumps(f'{method} {path} < 500')}: (r) => r.status < 500 }});"
            )
    if not steps:
        steps.append('  const r_0 = http.get(BASE_URL + "/");\n  check(r_0, { "/ < 500": (r) => r.status < 500 });')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "import http from 'k6/http';\n"
        "import { check, sleep } from 'k6';\n\n"
        f"export const options = {{ vus: 10, duration: '1m', thresholds: {{ http_req_duration: ['p(95)<{p95_budget_ms}'] }} }};\n"
        f"const BASE_URL = {json.dumps(target_url.rstrip('/'))};\n\n"
        "export default function () {\n"
        + "\n".join(steps)
        + "\n  sleep(0.2);\n}\n"
    )
    out_path.write_text(script, encoding="utf-8")
    return script


async def run_performance_probe(
    target_url: str,
    env_name: str = "local-sandbox",
    endpoints: list[str] | None = None,
    iterations: int = 12,
    profile: PerfProfile = "smoke",
    soak_duration_minutes: int = 120,
    p50_budget_ms: float | None = None,
    p90_budget_ms: float | None = None,
    p95_budget_ms: float = 250.0,
    p99_budget_ms: float | None = None,
    max_error_rate_pct: float = 1.0,
    min_rps: float = 0.0,
    fallback_app: Any | None = None,
    artifact_dir: Path | None = None,
) -> PerformanceReport:
    """Generate profile-aware k6 script and execute async latency/throughput benchmark."""
    validate_target_url(target_url)
    eps = endpoints or ["/health", "/api/catalog"]
    script_out = (artifact_dir or Path("artifacts")) / f"k6_{profile}_test.js"
    script_content = generate_k6_script(
        target_url,
        eps,
        script_out,
        profile=profile,
        soak_duration_minutes=soak_duration_minutes,
        p50_budget_ms=p50_budget_ms,
        p90_budget_ms=p90_budget_ms,
        p95_budget_ms=p95_budget_ms,
        p99_budget_ms=p99_budget_ms,
        max_error_rate_pct=max_error_rate_pct,
    )
    script_path = str(script_out)
    locust_out = (artifact_dir or Path("artifacts")) / f"locust_{profile}_test.py"
    locust_script_content = generate_locust_script(target_url, eps, locust_out)
    locust_script_path = str(locust_out)

    metrics: list[PerformanceEndpointMetric] = []
    client, _used_asgi = await open_target_client(target_url, fallback_app=fallback_app)
    async with client:
        for ep in eps:
            latencies: list[float] = []
            errors = 0
            wall_start = time.perf_counter()
            for _ in range(iterations):
                t0 = time.perf_counter()
                try:
                    resp = await client.get(ep)
                    if resp.status_code >= 400:
                        errors += 1
                except Exception:
                    errors += 1
                latencies.append((time.perf_counter() - t0) * 1000.0)
            wall_sec = max(0.001, time.perf_counter() - wall_start)
            latencies.sort()
            p50 = _percentile(latencies, 50)
            p90 = _percentile(latencies, 90)
            p95 = _percentile(latencies, 95)
            p99 = _percentile(latencies, 99)
            rps = round(iterations / wall_sec, 1)
            err_pct = round((errors / max(1, iterations)) * 100.0, 2)
            reg_pct = round(((p95 - p95_budget_ms) / p95_budget_ms) * 100.0, 1) if p95_budget_ms > 0 else 0.0
            sla_ok = (
                (p50_budget_ms is None or p50 <= p50_budget_ms)
                and (p90_budget_ms is None or p90 <= p90_budget_ms)
                and p95 <= p95_budget_ms
                and (p99_budget_ms is None or p99 <= p99_budget_ms)
                and err_pct <= max_error_rate_pct
                and rps >= min_rps
            )
            metrics.append(
                PerformanceEndpointMetric(
                    endpoint=ep,
                    requests=iterations,
                    p50_ms=p50,
                    p90_ms=p90,
                    p95_ms=p95,
                    p99_ms=p99,
                    rps=rps,
                    error_rate_pct=err_pct,
                    budget_p95_ms=p95_budget_ms,
                    regression_pct=reg_pct,
                    passed=sla_ok,
                )
            )

    return PerformanceReport(
        target_url=target_url,
        env_name=env_name,
        profile=profile,
        k6_script_path=script_path,
        k6_script_content=script_content,
        locust_script_path=locust_script_path,
        locust_script_content=locust_script_content,
        metrics=metrics,
        passed=all(m.passed for m in metrics),
    )
