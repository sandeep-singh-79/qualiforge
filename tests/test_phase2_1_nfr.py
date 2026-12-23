"""Phase 2.1 NFR Specialist Workers tests: Security, Performance (k6), Usability/UX, and API."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from apps.api.main import _load_sandbox_app, create_api_app
from packages.nfr.performance_worker import run_performance_probe
from packages.nfr.security_worker import run_security_scan
from packages.nfr.ux_worker import run_ux_audit


@pytest.mark.asyncio
async def test_security_worker_detects_idor_bug_and_passes_clean(tmp_path: Path) -> None:
    sandbox = _load_sandbox_app()
    # Clean baseline passes
    clean = await run_security_scan("http://localhost:8100", fallback_app=sandbox, artifact_dir=tmp_path)
    assert clean.passed is True
    assert clean.critical_count == 0
    assert (tmp_path / "security_scan.json").exists()
    assert any(f.finding_id == "SEC-SCHEMA-01" for f in clean.findings)
    assert any(f.finding_id == "SEC-ZAP-01" for f in clean.findings)

    # Enable BUG_AUTH_BYPASS_ORDERS via sandbox admin API and verify Security Worker catches it
    sc = TestClient(sandbox)
    sc.post("/_admin/bugs", json={"BUG_AUTH_BYPASS_ORDERS": True})
    try:
        buggy = await run_security_scan("http://localhost:8100", fallback_app=sandbox)
        assert buggy.passed is False
        assert buggy.critical_count >= 1
        idor = next(f for f in buggy.findings if f.finding_id == "SEC-IDOR-01")
        assert idor.passed is False
    finally:
        sc.post("/_admin/reset")


@pytest.mark.asyncio
async def test_performance_worker_generates_k6_and_measures_percentiles(tmp_path: Path) -> None:
    sandbox = _load_sandbox_app()
    report = await run_performance_probe(
        "http://localhost:8100",
        iterations=8,
        p95_budget_ms=500.0,
        fallback_app=sandbox,
        artifact_dir=tmp_path,
    )
    assert report.passed is True
    assert Path(report.k6_script_path).exists()
    assert Path(report.locust_script_path).exists()
    assert "k6/http" in Path(report.k6_script_path).read_text(encoding="utf-8")
    assert "class QAPipelineUser" in Path(report.locust_script_path).read_text(encoding="utf-8")
    assert len(report.metrics) == 2
    assert all(m.p95_ms >= m.p50_ms for m in report.metrics)


@pytest.mark.asyncio
async def test_ux_worker_audits_viewports_and_keyboard_nav() -> None:
    sandbox = _load_sandbox_app()
    ux = await run_ux_audit("http://localhost:8100", fallback_app=sandbox)
    assert ux.keyboard_nav_passed is True
    assert any(i.viewport == "desktop-1280x800" for i in ux.items)
    assert any(i.viewport == "mobile-390x844" for i in ux.items)


def test_nfr_api_endpoints_and_allowlist_guard(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    assert client.get("/api/nfr/latest").json() is None

    bad = client.post("/api/nfr/run", json={"target_url": "https://evil.example.com"}, headers={"X-Actor-Role": "qa_sdet"})
    assert bad.status_code == 400

    res = client.post(
        "/api/nfr/run",
        json={"env_name": "local-sandbox", "workers": ["security", "performance", "usability"], "p95_budget_ms": 500.0},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["env_name"] == "local-sandbox"
    assert body["security"]["passed"] is True
    assert body["performance"]["passed"] is True
    assert body["usability"] is not None
    assert client.get("/api/nfr/latest").json()["run_id"] == body["run_id"]


def test_nfr_import_k6_and_sarif_updates_dashboard(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Before NFR run/import, dashboard latest_nfr is None
    assert client.get("/api/dashboard").json()["latest_nfr"] is None

    # Import k6 summary JSON
    k6_res = client.post(
        "/api/nfr/import",
        json={
            "format": "k6_json",
            "env_name": "local-sandbox",
            "p95_budget_ms": 100.0,
            "payload": {
                "metrics": {
                    "http_req_duration": {"values": {"med": 12.0, "p(95)": 45.0, "p(99)": 80.0}},
                    "http_req_failed": {"values": {"rate": 0.0}},
                    "http_reqs": {"values": {"count": 100}},
                }
            },
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert k6_res.status_code == 200
    assert k6_res.json()["performance"]["passed"] is True
    assert k6_res.json()["performance"]["metrics"][0]["p95_ms"] == 45.0

    # Import SARIF 2.1.0 security report with a high finding
    sarif_res = client.post(
        "/api/nfr/import",
        json={
            "format": "sarif",
            "env_name": "local-sandbox",
            "payload": {
                "version": "2.1.0",
                "runs": [
                    {
                        "tool": {"driver": {"name": "Nuclei"}},
                        "results": [
                            {
                                "ruleId": "NUC-SQLI-1",
                                "level": "error",
                                "message": {"text": "Potential SQL injection parameter"},
                                "properties": {"severity": "high", "owasp": "A03:2021 Injection"},
                                "locations": [{"physicalLocation": {"artifactLocation": {"uri": "/api/orders"}}}],
                            }
                        ],
                    }
                ],
            },
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert sarif_res.status_code == 200
    body = sarif_res.json()
    assert body["security"]["passed"] is False
    assert body["security"]["high_count"] == 1
    assert body["overall_passed"] is False

    # Dashboard now reflects latest_nfr
    dash = client.get("/api/dashboard").json()
    assert dash["latest_nfr"]["run_id"] == body["run_id"]
    assert dash["latest_nfr"]["overall_passed"] is False


def test_nfr_import_jmeter_csv_and_statistics_json(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    jtl_csv = (
        "timeStamp,elapsed,label,responseCode,success\n"
        "1700000001000,25,GET /api/catalog,200,true\n"
        "1700000001100,40,GET /api/catalog,200,true\n"
        "1700000001200,90,POST /api/checkout,200,true\n"
    )
    csv_res = client.post(
        "/api/nfr/import",
        json={"format": "jmeter", "env_name": "local-sandbox", "p95_budget_ms": 100.0, "raw_text": jtl_csv},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert csv_res.status_code == 200
    assert csv_res.json()["performance"]["passed"] is True
    assert len(csv_res.json()["performance"]["metrics"]) == 2

    stats_res = client.post(
        "/api/nfr/import",
        json={
            "format": "jmeter",
            "env_name": "local-sandbox",
            "p95_budget_ms": 100.0,
            "payload": {
                "/api/orders": {
                    "transaction": "/api/orders",
                    "sampleCount": 50,
                    "errorPct": 0.0,
                    "medianResTime": 22.0,
                    "pct2ResTime": 145.0,
                    "pct3ResTime": 210.0,
                }
            },
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert stats_res.status_code == 200
    assert stats_res.json()["performance"]["passed"] is False
    assert stats_res.json()["performance"]["metrics"][0]["p95_ms"] == 145.0


def test_perf_profiles_p90_and_multi_metric_sla(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Stress profile generates stress stages + p90/p99/rps
    res = client.post(
        "/api/nfr/run",
        json={
            "env_name": "local-sandbox",
            "workers": ["performance"],
            "perf_profile": "stress",
            "p95_budget_ms": 500.0,
            "p99_budget_ms": 800.0,
            "max_error_rate_pct": 1.0,
            "min_rps": 1.0,
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert res.status_code == 200
    perf = res.json()["performance"]
    assert perf["profile"] == "stress"
    assert "target: 200" in perf["k6_script_content"]
    assert "QAPipelineUser" in perf["locust_script_content"]
    assert perf["metrics"][0]["p90_ms"] > 0
    assert perf["metrics"][0]["rps"] > 0

    # Import fails when p99_budget_ms or max_error_rate_pct is violated even if p95 passes
    fail_res = client.post(
        "/api/nfr/import",
        json={
            "format": "k6_json",
            "env_name": "local-sandbox",
            "perf_profile": "soak",
            "p95_budget_ms": 100.0,
            "p99_budget_ms": 120.0,
            "max_error_rate_pct": 0.5,
            "payload": {
                "metrics": {
                    "http_req_duration": {"values": {"med": 20.0, "p(90)": 65.0, "p(95)": 85.0, "p(99)": 180.0}},
                    "http_req_failed": {"values": {"rate": 0.02}},
                    "http_reqs": {"values": {"count": 500, "rate": 25.0}},
                }
            },
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert fail_res.status_code == 200
    imp_perf = fail_res.json()["performance"]
    assert imp_perf["profile"] == "soak"
    assert imp_perf["metrics"][0]["p90_ms"] == 65.0
    assert imp_perf["metrics"][0]["rps"] == 25.0
    assert imp_perf["passed"] is False


def test_soak_duration_and_p50_p90_budgets(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    res = client.post(
        "/api/nfr/run",
        json={
            "env_name": "local-sandbox",
            "workers": ["performance"],
            "perf_profile": "soak",
            "soak_duration_minutes": 45,
            "p50_budget_ms": 200.0,
            "p90_budget_ms": 300.0,
            "p95_budget_ms": 400.0,
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert res.status_code == 200
    perf = res.json()["performance"]
    assert "duration: '45m'" in perf["k6_script_content"]
    assert "'p(50)<200.0'" in perf["k6_script_content"]
    assert "'p(90)<300.0'" in perf["k6_script_content"]
    assert perf["metrics"][0]["p50_ms"] > 0
    assert perf["metrics"][0]["p90_ms"] > 0


def test_performance_baseline_persists_across_runs(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    first = client.post(
        "/api/nfr/import",
        json={
            "format": "k6_json",
            "env_name": "local-sandbox",
            "payload": {
                "endpoints": [
                    {"endpoint": "/health", "requests": 100, "p50_ms": 12, "p90_ms": 25, "p95_ms": 40, "p99_ms": 60, "rps": 50, "error_rate_pct": 0}
                ]
            },
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert first.status_code == 200
    metric1 = first.json()["performance"]["metrics"][0]
    assert metric1["baseline_p95_ms"] == 40
    second = client.post(
        "/api/nfr/import",
        json={
            "format": "k6_json",
            "env_name": "local-sandbox",
            "payload": {
                "endpoints": [
                    {"endpoint": "/health", "requests": 100, "p50_ms": 16, "p90_ms": 30, "p95_ms": 48, "p99_ms": 70, "rps": 40, "error_rate_pct": 0}
                ]
            },
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert second.status_code == 200
    metric2 = second.json()["performance"]["metrics"][0]
    assert metric2["baseline_p95_ms"] == 40
    assert metric2["delta_p95_pct"] == 20.0
    assert metric2["delta_p99_pct"] == 16.7


def test_nfr_import_rejects_malformed_numeric_payload(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    bad = client.post(
        "/api/nfr/import",
        json={
            "format": "k6_json",
            "env_name": "local-sandbox",
            "payload": {
                "endpoints": [
                    {"endpoint": "/health", "requests": 100, "p50_ms": 12, "p95_ms": "abc", "p99_ms": 60, "rps": 50, "error_rate_pct": 0}
                ]
            },
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert bad.status_code == 400
    assert "Invalid NFR import payload" in bad.json()["detail"]


def test_nfr_endpoints_require_run_pipeline_in_fail_closed_mode(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QA_ENV", "prod")
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    assert client.post("/api/nfr/run", json={"env_name": "local-sandbox"}).status_code == 401
    assert client.post("/api/nfr/import", json={"format": "k6_json", "payload": {"metrics": {}}}).status_code == 401
    assert client.post("/api/nfr/ux-deep/run", json={"env_name": "local-sandbox"}).status_code == 401
    assert client.post("/api/nfr/performance/har-to-k6", json={"target_url": "http://localhost:8100", "har": {}}).status_code == 401


def test_nfr_import_and_ux_deep_reject_oversized_inputs(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    huge_csv = "timeStamp,elapsed,label,responseCode,success\n" + ("1,2,x,200,true\n" * 50001)
    imp = client.post("/api/nfr/import", json={"format": "jmeter", "raw_text": huge_csv}, headers={"X-Actor-Role": "qa_sdet"})
    assert imp.status_code in {400, 413}
    flows = ["/" + ("a" * 10)] * 21
    deep = client.post(
        "/api/nfr/ux-deep/run",
        json={"env_name": "local-sandbox", "flows": flows, "run_axe": False},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert deep.status_code == 413


def test_pipeline_run_optional_nfr_flag(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Default (include_nfr=False) does not run NFR
    r_off = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox"},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert r_off.status_code == 200
    assert r_off.json().get("nfr_report") is None
    assert client.get("/api/dashboard").json()["latest_nfr"] is None

    # With include_nfr=True, NFR suite runs and updates Dashboard + NFR latest
    r_on = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox", "include_nfr": True},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert r_on.status_code == 200
    nfr = r_on.json().get("nfr_report")
    assert nfr is not None
    assert nfr["overall_passed"] is True
    assert client.get("/api/dashboard").json()["latest_nfr"]["run_id"] == nfr["run_id"]


def test_nfr_skills_load_with_regulatory_guidance() -> None:
    from packages.agents.skill_loader import load_skill

    sec = load_skill("nfr-security-auditor")
    assert "regulatory-compliance-auditor" in sec.body

    perf = load_skill("nfr-performance-k6")
    assert "soak_duration_minutes" in perf.body and "p90_budget_ms" in perf.body

    ux = load_skill("nfr-ux-accessibility")
    assert "static" in ux.description.lower() and "heuristic" in ux.description.lower()
    assert "nfr-ux-accessibility-deep" in ux.body

    ux_deep = load_skill("nfr-ux-accessibility-deep")
    assert "playwright" in ux_deep.body.lower() and "axe" in ux_deep.body.lower()
    assert "playwright" in ux_deep.description.lower() and "axe" in ux_deep.description.lower()

    manual = load_skill("manual-test-designer")
    assert "ManualTestCase" in manual.body and "SQL QA" in manual.body

    reg = load_skill("regulatory-compliance-auditor")
    assert "PCI-DSS" in reg.body and "HIPAA" in reg.body and "WCAG 2.0 / 2.1" in reg.body


def test_borrowed_qa_and_governance_skills_load() -> None:
    from packages.agents.skill_loader import load_skill

    for name in (
        "impact-analysis",
        "script-healer",
        "adversarial-review",
        "pre-increment-review",
        "memory-governance",
        "failure-analysis",
        "context-recovery",
    ):
        loaded = load_skill(name)
        assert loaded.name == name
        assert len(loaded.body) > 100


def test_all_skills_openai_compliant_and_least_privilege() -> None:
    import re
    import yaml

    skills_root = Path(__file__).resolve().parent.parent / "skills"
    name_re = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
    skill_dirs = [d for d in skills_root.iterdir() if d.is_dir() and not d.name.startswith("_")]
    assert len(skill_dirs) == 19

    for d in skill_dirs:
        md = d / "SKILL.md"
        assert md.exists(), f"Missing SKILL.md in {d.name}"
        raw = md.read_text(encoding="utf-8")
        assert raw.startswith("---\n")
        _, fm_str, _body = raw.split("---", 2)
        meta = yaml.safe_load(fm_str) or {}
        assert meta.get("name") == d.name
        assert name_re.match(meta["name"]) and len(meta["name"]) <= 64
        desc = str(meta.get("description", "")).strip()
        assert 0 < len(desc) <= 1024
        assert "use when" in desc.lower(), f"{d.name} missing 'Use when' trigger"
        assert meta.get("allowed-tools"), f"{d.name} missing least-privilege allowed-tools"
        assert meta.get("license") == "Apache-2.0", f"{d.name} missing license"
        assert meta.get("compatibility"), f"{d.name} missing compatibility"
        md_meta = meta.get("metadata") or {}
        assert md_meta.get("version") and md_meta.get("stage"), f"{d.name} missing metadata.version/stage"
        assert len(raw.splitlines()) <= 500


def test_nfr_worker_validation_import_isolation_and_persistence(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Empty or unknown workers must fail with 400 (never vacuously green)
    assert client.post(
        "/api/nfr/run",
        json={"env_name": "local-sandbox", "workers": []},
        headers={"X-Actor-Role": "qa_sdet"},
    ).status_code == 400
    assert client.post(
        "/api/nfr/run",
        json={"env_name": "local-sandbox", "workers": ["bogus"]},
        headers={"X-Actor-Role": "qa_sdet"},
    ).status_code == 400

    # Import k6_json first
    r1 = client.post(
        "/api/nfr/import",
        json={
            "format": "k6_json",
            "env_name": "local-sandbox",
            "payload": {"metrics": {"http_req_duration": {"values": {"med": 10.0, "p(95)": 30.0}}}},
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert r1.status_code == 200
    assert r1.json()["performance"] is not None
    assert r1.json()["security"] is None

    # Subsequent SARIF import on a second registered env must NOT blend stale performance from previous run
    client.post(
        "/api/settings/environments",
        json={"name": "staging-app", "base_url": "https://app.staging.internal"},
        headers={"X-Actor-Role": "admin"},
    )
    r2 = client.post(
        "/api/nfr/import",
        json={
            "format": "sarif",
            "env_name": "staging-app",
            "payload": {"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "ZAP"}}, "results": []}]},
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert r2.status_code == 200
    assert r2.json()["security"] is not None
    assert r2.json()["performance"] is None
    assert r2.json()["usability"] is None

    # Recreate FastAPI app on same SQLite DB -> latest NFR persists across restart
    api_restarted = create_api_app(root_dir=tmp_path)
    client2 = TestClient(api_restarted)
    latest = client2.get("/api/nfr/latest").json()
    assert latest is not None
    assert latest["run_id"] == r2.json()["run_id"]
    assert client2.get("/api/dashboard").json()["latest_nfr"]["run_id"] == r2.json()["run_id"]


def test_steer_preserves_nfr_workers_import_env_404_and_source_run_id(tmp_path: Path) -> None:
    from sqlmodel import Session, select
    from packages.core.db import get_engine
    from packages.core.models import NfrReportRow

    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # 1. Unknown env_name on import -> 404
    bad_imp = client.post(
        "/api/nfr/import",
        json={
            "format": "k6_json",
            "env_name": "nonexistent-env",
            "payload": {"metrics": {"http_req_duration": {"values": {"med": 10.0, "p(95)": 20.0}}}},
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert bad_imp.status_code == 404

    # 2. Pipeline run with include_nfr=True and subset nfr_workers=['security']
    r1 = client.post(
        "/api/pipeline/run",
        json={"jira_key": "SHOP-101", "env_name": "local-sandbox", "include_nfr": True, "nfr_workers": ["security"]},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["nfr_report"]["security"] is not None
    assert body1["nfr_report"]["performance"] is None
    assert body1["nfr_report"]["usability"] is None

    # Verify source_run_id linkage persisted on NfrReportRow
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    with Session(engine) as session:
        row = session.exec(select(NfrReportRow).where(NfrReportRow.run_id == body1["nfr_report"]["run_id"])).first()
        assert row is not None
        assert row.source_run_id == body1["run_id"]

    # 3. Steer preserves nfr_workers=['security'] (does not expand to all 3)
    steer = client.post(
        f"/api/pipeline/{body1['run_id']}/steer",
        json={
            "event_id": "steer-nfr-1",
            "run_id": body1["run_id"],
            "checkpoint": "risk_test_plan",
            "actor_id": "qa-1",
            "edge_case_prompts": ["Check idempotency"],
        },
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert steer.status_code == 200
    s_nfr = steer.json()["nfr_report"]
    assert s_nfr["security"] is not None
    assert s_nfr["performance"] is None
    assert s_nfr["usability"] is None


def test_ux_deep_endpoint_and_gate_behavior(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from packages.core.contracts import UxDeepFlowResult, UxDeepViolation
    from packages.nfr import ux_deep_worker

    async def _passing_browser_audit(target_url: str, flows: list[str], run_axe: bool):
        assert target_url == "http://localhost:8100"
        return [
            UxDeepFlowResult(
                flow=flows[0],
                viewport="desktop-1280x800",
                keyboard_steps=4,
                focus_visible_passed=True,
                accessible_names_passed=True,
                axe_violations=[],
                passed=True,
            ),
            UxDeepFlowResult(
                flow=flows[0],
                viewport="mobile-390x844",
                keyboard_steps=4,
                focus_visible_passed=True,
                accessible_names_passed=True,
                axe_violations=[],
                passed=True,
            ),
        ]

    monkeypatch.setattr(ux_deep_worker, "_execute_browser_audit", _passing_browser_audit)
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    # Guardrails: non-allowlisted URL -> 400, unknown env -> 404
    assert client.post(
        "/api/nfr/ux-deep/run",
        json={"target_url": "https://evil.example.com"},
        headers={"X-Actor-Role": "qa_sdet"},
    ).status_code == 400
    assert client.post(
        "/api/nfr/ux-deep/run",
        json={"env_name": "missing-env"},
        headers={"X-Actor-Role": "qa_sdet"},
    ).status_code == 404

    res = client.post(
        "/api/nfr/ux-deep/run",
        json={"env_name": "local-sandbox", "flows": ["/"], "run_axe": True},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["overall_passed"] is True
    assert body["axe_critical_count"] == 0
    assert body["axe_serious_count"] == 0
    assert len(body["flows"]) == 2
    assert len(body["artifacts"]) >= 1
    assert Path(body["artifacts"][0]).exists()
    assert body["flows"][0]["visual_diff_pct"] == 0.0
    assert body["flows"][0]["layout_diff_pct"] == 0.0
    assert client.get("/api/nfr/latest").json() is None
    deep_latest = client.get("/api/nfr/ux-deep/latest").json()
    assert deep_latest is not None and deep_latest["run_id"] == body["run_id"]
    ux_deep_routes = [r for r in api.routes if getattr(r, "path", None) == "/api/nfr/ux-deep/run"]
    assert len(ux_deep_routes) == 1

    # Gate behavior: serious axe violation fails overall_passed
    async def _failing_browser_audit(target_url: str, flows: list[str], run_axe: bool):
        return [
            UxDeepFlowResult(
                flow=flows[0],
                viewport="desktop-1280x800",
                keyboard_steps=3,
                focus_visible_passed=True,
                accessible_names_passed=True,
                axe_violations=[
                    UxDeepViolation(
                        rule_id="color-contrast",
                        impact="serious",
                        flow=flows[0],
                        viewport="desktop-1280x800",
                        selector="#checkout-btn",
                        summary="Elements must meet minimum color contrast ratio thresholds",
                    )
                ],
                passed=False,
            )
        ]

    monkeypatch.setattr(ux_deep_worker, "_execute_browser_audit", _failing_browser_audit)
    fail_res = client.post(
        "/api/nfr/ux-deep/run",
        json={"env_name": "local-sandbox", "flows": ["/"], "run_axe": True},
        headers={"X-Actor-Role": "qa_sdet"},
    )
    assert fail_res.status_code == 200
    fail_body = fail_res.json()
    assert fail_body["overall_passed"] is False
    assert fail_body["axe_serious_count"] == 1
    assert fail_body["flows"][0]["passed"] is False


@pytest.mark.asyncio
async def test_ux_deep_real_playwright_smoke(tmp_path: Path) -> None:
    from apps.api.main import _load_sandbox_app
    from packages.core.contracts import UsabilityUxDeepReport
    from packages.nfr.ux_deep_worker import PlaywrightUnavailableError, run_ux_deep_audit

    try:
        report = await run_ux_deep_audit(
            target_url="http://localhost:8100",
            env_name="local-sandbox",
            fallback_app=_load_sandbox_app(),
            artifact_dir=tmp_path,
            flows=["/"],
            run_axe=True,
        )
    except PlaywrightUnavailableError as exc:
        import os
        if os.environ.get("CI") == "true" or os.environ.get("QA_REQUIRE_PLAYWRIGHT") == "1":
            pytest.fail(f"Playwright runtime required in CI/strict mode: {exc}")
        pytest.skip(f"Playwright runtime unavailable: {exc}")
    except Exception as exc:
        if "Executable doesn't exist" in str(exc) or "browser" in str(exc).lower():
            import os
            if os.environ.get("CI") == "true" or os.environ.get("QA_REQUIRE_PLAYWRIGHT") == "1":
                pytest.fail(f"Playwright browser binary required in CI/strict mode: {exc}")
            pytest.skip(f"Playwright browser binary unavailable: {exc}")
        raise

    assert isinstance(report, UsabilityUxDeepReport)
    assert report.run_id
    assert len(report.flows) > 0
    assert len(report.artifacts) > 0 and Path(report.artifacts[0]).name == "ux_deep_summary.json"
    assert Path(report.artifacts[0]).exists()


def test_visual_diff_pct_stays_bounded_for_full_channel_difference(tmp_path: Path) -> None:
    from packages.nfr.ux_deep_worker import _compute_visual_diff_pct

    pil = pytest.importorskip("PIL.Image")
    white = tmp_path / "white.png"
    black = tmp_path / "black.png"
    pil.new("RGBA", (1, 1), (255, 255, 255, 255)).save(white)
    pil.new("RGBA", (1, 1), (0, 0, 0, 0)).save(black)
    diff_pct = _compute_visual_diff_pct(white, black)
    assert 0.0 <= diff_pct <= 100.0
