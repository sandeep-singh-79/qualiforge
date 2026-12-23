"""External NFR result importers (k6 JSON, JMeter JSON/JTL CSV & SARIF 2.1.0)."""
from __future__ import annotations

import csv
import io
import math
from typing import Any, Literal
from packages.core.contracts import (
    PerformanceEndpointMetric,
    PerformanceReport,
    SecurityFinding,
    SecurityScanReport,
)


def _pct(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = max(0, min(len(sorted_vals) - 1, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 2)


def _to_float(value: Any, field: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric, got {value!r}") from exc


def _to_int(value: Any, field: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an integer, got {value!r}") from exc


def _sla_passed(
    p50: float,
    p90: float,
    p95: float,
    p99: float,
    err_pct: float,
    rps: float,
    p50_budget_ms: float | None,
    p90_budget_ms: float | None,
    p95_budget_ms: float,
    p99_budget_ms: float | None,
    max_error_rate_pct: float,
    min_rps: float,
) -> bool:
    return (
        (p50_budget_ms is None or p50 <= p50_budget_ms)
        and (p90_budget_ms is None or p90 <= p90_budget_ms)
        and p95 <= p95_budget_ms
        and (p99_budget_ms is None or p99 <= p99_budget_ms)
        and err_pct <= max_error_rate_pct
        and rps >= min_rps
    )


def import_k6_summary(
    payload: dict[str, Any],
    env_name: str = "imported",
    target_url: str = "http://localhost:8100",
    p95_budget_ms: float = 250.0,
    profile: Literal["smoke", "load", "stress", "soak"] = "load",
    p50_budget_ms: float | None = None,
    p90_budget_ms: float | None = None,
    p99_budget_ms: float | None = None,
    max_error_rate_pct: float = 1.0,
    min_rps: float = 0.0,
) -> PerformanceReport:
    """Parse k6 `--summary-export` JSON (or custom endpoint list) into PerformanceReport."""
    metrics: list[PerformanceEndpointMetric] = []

    if isinstance(payload.get("endpoints"), list):
        for idx, ep in enumerate(payload["endpoints"]):
            p50 = _to_float(ep.get("p50_ms", 0.0), "endpoints[].p50_ms")
            p90 = _to_float(ep.get("p90_ms", p50), "endpoints[].p90_ms")
            p95 = _to_float(ep.get("p95_ms", 0.0), "endpoints[].p95_ms")
            p99 = _to_float(ep.get("p99_ms", p95), "endpoints[].p99_ms")
            rps = _to_float(ep.get("rps", 0.0), "endpoints[].rps")
            err = _to_float(ep.get("error_rate_pct", 0.0), "endpoints[].error_rate_pct")
            reg = round(((p95 - p95_budget_ms) / p95_budget_ms) * 100.0, 1) if p95_budget_ms > 0 else 0.0
            metrics.append(
                PerformanceEndpointMetric(
                    endpoint=str(ep.get("endpoint") or f"/endpoint-{idx + 1}"),
                    requests=_to_int(ep.get("requests", 1), "endpoints[].requests"),
                    p50_ms=round(p50, 2),
                    p90_ms=round(p90, 2),
                    p95_ms=round(p95, 2),
                    p99_ms=round(p99, 2),
                    rps=round(rps, 1),
                    error_rate_pct=round(err, 2),
                    budget_p95_ms=p95_budget_ms,
                    regression_pct=reg,
                    passed=_sla_passed(p50, p90, p95, p99, err, rps, p50_budget_ms, p90_budget_ms, p95_budget_ms, p99_budget_ms, max_error_rate_pct, min_rps),
                )
            )
    else:
        raw_metrics = payload.get("metrics") or {}
        dur = (raw_metrics.get("http_req_duration") or {}).get("values") or raw_metrics.get("http_req_duration") or {}
        failed = (raw_metrics.get("http_req_failed") or {}).get("values") or raw_metrics.get("http_req_failed") or {}
        reqs = (raw_metrics.get("http_reqs") or {}).get("values") or raw_metrics.get("http_reqs") or {}

        p50 = _to_float(dur.get("med", dur.get("p(50)", 0.0)), "metrics.http_req_duration.med")
        p90 = _to_float(dur.get("p(90)", p50), "metrics.http_req_duration.p(90)")
        p95 = _to_float(dur.get("p(95)", dur.get("avg", 0.0)), "metrics.http_req_duration.p(95)")
        p99 = _to_float(dur.get("p(99)", dur.get("max", p95)), "metrics.http_req_duration.p(99)")
        err_rate = round(_to_float(failed.get("rate", 0.0), "metrics.http_req_failed.rate") * 100.0, 2)
        count = _to_int(reqs.get("count", 1), "metrics.http_reqs.count")
        rps = round(_to_float(reqs.get("rate", 0.0), "metrics.http_reqs.rate"), 1)
        reg = round(((p95 - p95_budget_ms) / p95_budget_ms) * 100.0, 1) if p95_budget_ms > 0 else 0.0
        metrics.append(
            PerformanceEndpointMetric(
                endpoint="k6-summary (all requests)",
                requests=count,
                p50_ms=round(p50, 2),
                p90_ms=round(p90, 2),
                p95_ms=round(p95, 2),
                p99_ms=round(p99, 2),
                rps=rps,
                error_rate_pct=err_rate,
                budget_p95_ms=p95_budget_ms,
                regression_pct=reg,
                passed=_sla_passed(p50, p90, p95, p99, err_rate, rps, p50_budget_ms, p90_budget_ms, p95_budget_ms, p99_budget_ms, max_error_rate_pct, min_rps),
            )
        )

    return PerformanceReport(
        target_url=target_url,
        env_name=env_name,
        profile=profile,
        k6_script_path="imported://k6-summary.json",
        k6_script_content="// Imported from external k6 --summary-export JSON",
        locust_script_path="",
        locust_script_content="",
        metrics=metrics,
        passed=all(m.passed for m in metrics) if metrics else True,
    )


def import_jmeter_results(
    payload: dict[str, Any] | None = None,
    raw_text: str | None = None,
    env_name: str = "imported",
    target_url: str = "http://localhost:8100",
    p95_budget_ms: float = 250.0,
    profile: Literal["smoke", "load", "stress", "soak"] = "load",
    p50_budget_ms: float | None = None,
    p90_budget_ms: float | None = None,
    p99_budget_ms: float | None = None,
    max_error_rate_pct: float = 1.0,
    min_rps: float = 0.0,
    max_rows: int = 5000,
) -> PerformanceReport:
    """Parse JMeter statistics.json or .jtl CSV into PerformanceReport."""
    metrics: list[PerformanceEndpointMetric] = []

    if raw_text and raw_text.strip():
        reader = csv.DictReader(io.StringIO(raw_text.strip()))
        grouped: dict[str, list[tuple[float, bool, float]]] = {}
        row_count = 0
        for row in reader:
            row_count += 1
            if row_count > max_rows:
                raise ValueError(f"jmeter.csv contains too many rows ({row_count}); max supported is {max_rows}")
            label = (row.get("label") or row.get("Label") or "JMeter-Sample").strip()
            elapsed = _to_float(row.get("elapsed") or row.get("Elapsed") or 0.0, "jmeter.csv.elapsed")
            ts = _to_float(row.get("timeStamp") or row.get("TimeStamp") or 0.0, "jmeter.csv.timeStamp")
            ok_raw = str(row.get("success") or row.get("Success") or "true").strip().lower()
            grouped.setdefault(label, []).append((elapsed, ok_raw == "true", ts))

        for label, samples in grouped.items():
            latencies = sorted(s[0] for s in samples)
            timestamps = [s[2] for s in samples if s[2] > 0]
            dur_sec = max(1.0, (max(timestamps) - min(timestamps)) / 1000.0) if len(timestamps) >= 2 else 1.0
            rps = round(len(samples) / dur_sec, 1)
            errors = sum(1 for _, ok, _ in samples if not ok)
            p50 = _pct(latencies, 50)
            p90 = _pct(latencies, 90)
            p95 = _pct(latencies, 95)
            p99 = _pct(latencies, 99)
            err_pct = round((errors / max(1, len(samples))) * 100.0, 2)
            reg = round(((p95 - p95_budget_ms) / p95_budget_ms) * 100.0, 1) if p95_budget_ms > 0 else 0.0
            metrics.append(
                PerformanceEndpointMetric(
                    endpoint=label,
                    requests=len(samples),
                    p50_ms=p50,
                    p90_ms=p90,
                    p95_ms=p95,
                    p99_ms=p99,
                    rps=rps,
                    error_rate_pct=err_pct,
                    budget_p95_ms=p95_budget_ms,
                    regression_pct=reg,
                    passed=_sla_passed(p50, p90, p95, p99, err_pct, rps, p50_budget_ms, p90_budget_ms, p95_budget_ms, p99_budget_ms, max_error_rate_pct, min_rps),
                )
            )
    elif payload:
        keys = [k for k in payload if k != "Total"] or (["Total"] if "Total" in payload else [])
        for label in keys:
            stats = payload.get(label)
            if not isinstance(stats, dict):
                continue
            p50 = round(_to_float(stats.get("medianResTime", 0.0), "jmeter.stats.medianResTime"), 2)
            p90 = round(_to_float(stats.get("pct1ResTime", p50), "jmeter.stats.pct1ResTime"), 2)
            p95 = round(_to_float(stats.get("pct2ResTime", stats.get("meanResTime", p50)), "jmeter.stats.pct2ResTime"), 2)
            p99 = round(_to_float(stats.get("pct3ResTime", stats.get("maxResTime", p95)), "jmeter.stats.pct3ResTime"), 2)
            rps = round(_to_float(stats.get("throughput", 0.0), "jmeter.stats.throughput"), 1)
            err_pct = round(_to_float(stats.get("errorPct", 0.0), "jmeter.stats.errorPct"), 2)
            count = _to_int(stats.get("sampleCount", 1), "jmeter.stats.sampleCount")
            reg = round(((p95 - p95_budget_ms) / p95_budget_ms) * 100.0, 1) if p95_budget_ms > 0 else 0.0
            metrics.append(
                PerformanceEndpointMetric(
                    endpoint=str(stats.get("transaction") or label),
                    requests=count,
                    p50_ms=p50,
                    p90_ms=p90,
                    p95_ms=p95,
                    p99_ms=p99,
                    rps=rps,
                    error_rate_pct=err_pct,
                    budget_p95_ms=p95_budget_ms,
                    regression_pct=reg,
                    passed=_sla_passed(p50, p90, p95, p99, err_pct, rps, p50_budget_ms, p90_budget_ms, p95_budget_ms, p99_budget_ms, max_error_rate_pct, min_rps),
                )
            )

    return PerformanceReport(
        target_url=target_url,
        env_name=env_name,
        profile=profile,
        k6_script_path="imported://jmeter-results",
        k6_script_content="// Imported from Apache JMeter (statistics.json or .jtl CSV)",
        locust_script_path="",
        locust_script_content="",
        metrics=metrics,
        passed=all(m.passed for m in metrics) if metrics else True,
    )


def import_sarif_report(
    payload: dict[str, Any],
    env_name: str = "imported",
    target_url: str = "http://localhost:8100",
) -> SecurityScanReport:
    """Parse SARIF 2.1.0 JSON (OWASP ZAP, Nuclei, Trivy, Semgrep) into SecurityScanReport."""
    level_map = {"error": "high", "warning": "medium", "note": "low", "none": "low"}
    findings: list[SecurityFinding] = []

    for run in payload.get("runs") or []:
        tool_name = ((run.get("tool") or {}).get("driver") or {}).get("name", "SARIF")
        for idx, res in enumerate(run.get("results") or []):
            rule_id = str(res.get("ruleId") or f"SARIF-{idx + 1}")
            raw_level = str(res.get("level") or "warning").lower()
            props = res.get("properties") or {}
            sev = str(props.get("severity") or level_map.get(raw_level, "medium")).lower()
            if sev not in {"critical", "high", "medium", "low"}:
                sev = "medium"
            msg = ((res.get("message") or {}).get("text")) or rule_id
            locs = res.get("locations") or []
            uri = (
                (((locs[0].get("physicalLocation") or {}).get("artifactLocation") or {}).get("uri"))
                if locs
                else target_url
            ) or target_url
            findings.append(
                SecurityFinding(
                    finding_id=rule_id,
                    category="openapi_fuzz",
                    owasp_category=str(props.get("owasp") or f"Imported ({tool_name})"),
                    severity=sev,  # type: ignore[arg-type]
                    endpoint=str(uri),
                    summary=str(msg),
                    passed=False,
                    evidence=f"SARIF level={raw_level} tool={tool_name}",
                )
            )

    critical_count = sum(1 for f in findings if not f.passed and f.severity == "critical")
    high_count = sum(1 for f in findings if not f.passed and f.severity == "high")
    return SecurityScanReport(
        target_url=target_url,
        env_name=env_name,
        findings=findings,
        critical_count=critical_count,
        high_count=high_count,
        passed=(critical_count == 0 and high_count == 0),
        artifacts=["imported://sarif-2.1.0.json"],
    )
