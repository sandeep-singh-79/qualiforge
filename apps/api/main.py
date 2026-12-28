"""FastAPI Backend for Agentic QA Pipeline (Web UI + CLI)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from apps.api.ext_router import create_extension_router
from packages.agents.ambiguity import audit_story_invest
from packages.agents.campaign_runner import (
    export_campaign_package,
    ingest_campaign_results,
    run_campaign,
    serialize_campaign_definition,
    serialize_campaign_run,
)
from packages.agents.chatops import parse_chatops_command
from packages.agents.closed_loop import analyze_escaped_defect, detect_spec_drift
from packages.agents.generator import GenerationPayloadError
from packages.agents.graph import build_pipeline_graph
from packages.agents.llm_router import LLMRouter
from packages.agents.optimizer import (
    decide_optimizer_proposal,
    list_optimizer_proposals,
    propose_skill_update,
)
from packages.agents.release_publisher import publish_release_briefing
from packages.agents.release_readiness import evaluate_release_readiness
from packages.agents.shadow_replay import classify_shadow_replay
from packages.agents.skill_graph import (
    build_live_worker_executor,
    build_skill_router_graph,
)
from packages.agents.skill_loader import load_skill_registry
from packages.agents.story_splitter import propose_story_split
from packages.connectors import load_openapi_from_url, parse_openapi_spec
from packages.connectors.factory import build_connectors, build_extended_connectors
from packages.core.code_graph import (
    CodeGraphQueryError,
    CodeGraphRefreshError,
    query_code_graph,
)
from packages.core.contracts import (
    CircuitBreakerConfig,
    DefectDraft,
    EnvironmentProfile,
    HardeningConfig,
    HumanSteeringEvent,
    NfrSuiteReport,
    PipelineRunRequest,
    ReleaseWaiver,
    SubagentTask,
)
from packages.core.dashboard import build_dashboard_payload, compute_sprint_readiness
from packages.core.db import (
    ConcurrencyConflictError,
    get_engine,
    init_db,
    sqlcipher_runtime_available,
    update_with_occ,
)
from packages.core.environments import (
    delete_environment,
    get_environment,
    list_environments,
    set_default_environment,
    upsert_environment,
)
from packages.core.hardening import HardeningStore
from packages.core.models import (
    CampaignDefinition,
    CampaignRun,
    DefectDraftItem,
    Requirement,
)
from packages.core.openapi_diff import run_openapi_breaking_gate
from packages.core.outbox import (
    build_idempotency_key,
    enqueue_sync,
    flush_outbox,
    replay_dead_letter_outbox,
)
from packages.core.planning_memory import (
    REJECTION_TAGS,
    get_execution_plan,
    list_decisions,
    list_learning_candidates,
    log_decision,
    plan_seed_from_plan_md,
    promote_learning_candidate,
    record_learning_candidate,
    upsert_execution_plan,
)
from packages.core.preflight import run_preflight_canary
from packages.core.rbac import require_permission
from packages.core.retention import enforce_artifact_retention
from packages.core.safety import (
    TargetNotAllowedError,
    presidio_analyzer_available,
    redact_dlp,
    set_dlp_profile,
    validate_mutation_target,
    validate_target_url,
)
from packages.core.secrets import SecretStore
from packages.core.tdm import (
    generate_fixtures_for_story,
    get_auth_persona_pool,
    reset_tdm_target,
)
from packages.core.tdm_leases import (
    checkout_tdm_lease,
    list_tdm_leases,
    release_tdm_lease,
)
from packages.core.traceability import (
    apply_performance_baseline,
    get_latest_nfr_report,
    get_latest_subagent_trace,
    get_latest_ux_deep_report,
    get_traceability_graph,
    persist_pipeline_traceability,
    save_nfr_report,
    save_subagent_trace,
)
from packages.nfr.importers import (
    import_jmeter_results,
    import_k6_summary,
    import_sarif_report,
)
from packages.nfr.performance_worker import har_to_k6_script, run_performance_probe
from packages.nfr.security_worker import run_security_scan
from packages.nfr.ux_deep_worker import PlaywrightUnavailableError, run_ux_deep_audit
from packages.nfr.ux_worker import run_ux_audit
from packages.runners.explorer import discover_target_profile


def _load_sandbox_app():
    app_path = Path(__file__).resolve().parent.parent.parent / "sandbox-target" / "app.py"
    spec = importlib.util.spec_from_file_location("sandbox_target_api_main", app_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.app


class ProviderKeyRequest(BaseModel):
    provider: str
    api_key: str = ""


class IntegrationCredsRequest(BaseModel):
    tool: str
    base_url: str = ""
    username: str = ""
    token: str = ""


class RunRequest(PipelineRunRequest):
    pass


class DefectDecisionRequest(BaseModel):
    decision: str
    rejection_reason: str | None = None
    rejection_tag: str | None = None
    expected_version: int | None = None
    actor_id: str = "local-user"


class DefectDraftUpsertRequest(BaseModel):
    id: str | None = None
    jira_key: str
    summary: str
    description: str = ""
    expected_behavior: str = ""
    actual_behavior: str = ""
    evidence_paths: list[str] = Field(default_factory=list)
    classification: str = "product_bug"
    actor_id: str = "ui-user"


class DefectDraftLogRequest(BaseModel):
    actor_id: str = "ui-user"


class NfrRunRequest(BaseModel):
    env_name: str | None = None
    target_url: str | None = None
    workers: list[str] = Field(default_factory=lambda: ["security", "performance", "usability"])
    perf_profile: str = "smoke"
    soak_duration_minutes: int = 120
    p50_budget_ms: float | None = None
    p90_budget_ms: float | None = None
    p95_budget_ms: float = 250.0
    p99_budget_ms: float | None = None
    max_error_rate_pct: float = 1.0
    min_rps: float = 0.0


class NfrImportRequest(BaseModel):
    format: str  # "k6_json" | "jmeter" | "sarif"
    env_name: str | None = None
    target_url: str | None = None
    perf_profile: str = "load"
    p50_budget_ms: float | None = None
    p90_budget_ms: float | None = None
    p95_budget_ms: float = 250.0
    p99_budget_ms: float | None = None
    max_error_rate_pct: float = 1.0
    min_rps: float = 0.0
    payload: dict[str, Any] | None = None
    raw_text: str | None = None


class UxDeepRunRequest(BaseModel):
    env_name: str | None = None
    target_url: str | None = None
    flows: list[str] | None = None
    run_axe: bool = True


class CodeGraphQueryRequest(BaseModel):
    symbols: list[str] = Field(default_factory=list)
    max_depth: int = Field(default=2, ge=1, le=6)
    refresh: bool = False
    prefer_live_mcp: bool = True


MAX_UX_DEEP_FLOWS = 20
MAX_UX_DEEP_FLOW_LEN = 256
MAX_IMPORT_RAW_TEXT_BYTES = 500_000
MAX_IMPORT_PAYLOAD_BYTES = 750_000


class RouterDryRunRequest(BaseModel):
    task_input: str = "Run parallel NFR suite"
    stage: str | None = None
    selected_skills: list[str] | None = None


class EscapedDefectRequest(BaseModel):
    jira_key: str = "SHOP-101"
    bug_summary: str
    error_signature: str
    telemetry_source: str = "sentry"
    endpoint: str = "/api/checkout"


class SpecDriftRequest(BaseModel):
    jira_key: str = "SHOP-101"
    acceptance_criteria: list[str] | None = None
    openapi_paths: dict[str, list[str]] | None = None
    target_url: str | None = None


class PlanningUpdateRequest(BaseModel):
    run_id: str
    jira_key: str
    phase: str
    goal: str
    assumptions: list[Any] = Field(default_factory=list)
    open_questions: list[Any] = Field(default_factory=list)
    steps: list[Any] = Field(default_factory=list)
    decisions: list[Any] = Field(default_factory=list)
    status: str = "running"


def create_api_app(root_dir: Path | None = None) -> FastAPI:
    base = root_dir or Path(__file__).resolve().parent.parent.parent
    api = FastAPI(title="Agentic QA Pipeline API", version="0.1.0")

    @api.exception_handler(ConcurrencyConflictError)
    async def _occ_conflict_handler(_request: Request, exc: ConcurrencyConflictError) -> JSONResponse:
        return JSONResponse(status_code=409, content=exc.to_envelope())
    api.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    hardening_store = HardeningStore(base)
    hardening_cfg = hardening_store.load()
    if hardening_cfg.dlp_profile == "presidio" and not presidio_analyzer_available():
        raise RuntimeError("hardening_config.json requests Presidio profile but presidio runtime is unavailable.")
    if hardening_cfg.dlp_profile:
        set_dlp_profile(hardening_cfg.dlp_profile)
    sqlcipher_runtime_active = (
        hardening_cfg.sqlcipher_profile_enabled
        and bool(os.getenv("SQLCIPHER_KEY", "").strip())
        and sqlcipher_runtime_available()
    )
    engine = get_engine(
        f"sqlite:///{base / 'pipeline.db'}",
        sqlcipher_profile=hardening_cfg.sqlcipher_profile_enabled,
        sqlcipher_key=os.getenv("SQLCIPHER_KEY"),
    )
    init_db(engine)
    secrets = SecretStore(base)
    router = LLMRouter(breaker_path=base / "circuit_breakers.json")
    jira, _conf, tm = build_connectors(secrets, engine=engine)
    ext_connectors = build_extended_connectors(secrets)
    sandbox_app = _load_sandbox_app()

    run_store: dict[str, dict[str, Any]] = {}
    waivers_store: list[ReleaseWaiver] = []
    VALID_NFR_WORKERS = {"security", "performance", "usability"}
    api.include_router(create_extension_router())

    def _validate_nfr_workers(workers: list[str]) -> set[str]:
        if not workers:
            raise HTTPException(status_code=400, detail="At least one NFR worker must be selected (security, performance, usability).")
        unknown = sorted(set(workers) - VALID_NFR_WORKERS)
        if unknown:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown NFR worker(s): {', '.join(unknown)}. Valid workers: security, performance, usability.",
            )
        return set(workers)

    def _validate_ux_deep_flows(flows: list[str] | None) -> list[str] | None:
        if flows is None:
            return None
        if len(flows) > MAX_UX_DEEP_FLOWS:
            raise HTTPException(status_code=413, detail=f"Too many flows. Max allowed is {MAX_UX_DEEP_FLOWS}.")
        for flow in flows:
            if len(flow) > MAX_UX_DEEP_FLOW_LEN:
                raise HTTPException(status_code=413, detail=f"Flow path too long. Max length is {MAX_UX_DEEP_FLOW_LEN}.")
        return flows

    def _enforce_import_size_limits(req: NfrImportRequest) -> None:
        if req.raw_text and len(req.raw_text.encode("utf-8")) > MAX_IMPORT_RAW_TEXT_BYTES:
            raise HTTPException(status_code=413, detail=f"raw_text exceeds max size ({MAX_IMPORT_RAW_TEXT_BYTES} bytes).")
        if req.payload is not None:
            payload_bytes = len(json.dumps(req.payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
            if payload_bytes > MAX_IMPORT_PAYLOAD_BYTES:
                raise HTTPException(status_code=413, detail=f"payload exceeds max size ({MAX_IMPORT_PAYLOAD_BYTES} bytes).")

    @api.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @api.get("/api/settings/providers", dependencies=[Depends(require_permission("manage_admin"))])
    def get_providers() -> list[dict]:
        return secrets.list_masked_providers()

    @api.post("/api/settings/providers", dependencies=[Depends(require_permission("manage_admin"))])
    def save_provider(req: ProviderKeyRequest) -> dict:
        if req.provider != "ollama" and not req.api_key.strip():
            raise HTTPException(status_code=400, detail="API key is required for this provider")
        if req.api_key.strip():
            secrets.set_provider_key(req.provider, req.api_key)
        return {"saved": True, "providers": secrets.list_masked_providers()}

    @api.post("/api/settings/providers/test", dependencies=[Depends(require_permission("manage_admin"))])
    def test_provider(req: ProviderKeyRequest) -> dict:
        has_key = bool(req.api_key.strip() or secrets.get_provider_key(req.provider))
        ok = req.provider == "ollama" or has_key
        return {"provider": req.provider, "ok": ok, "mode": "live" if has_key else "offline-demo"}

    @api.get("/api/settings/integrations", dependencies=[Depends(require_permission("manage_admin"))])
    def get_integrations() -> list[dict]:
        return secrets.list_masked_integrations()

    @api.post("/api/settings/integrations", dependencies=[Depends(require_permission("manage_admin"))])
    def save_integration(req: IntegrationCredsRequest) -> dict:
        if not req.token.strip():
            raise HTTPException(status_code=400, detail="Token / API key is required")
        secrets.set_integration_creds(req.tool, req.base_url, req.username, req.token)
        return {"saved": True, "integrations": secrets.list_masked_integrations()}

    @api.post("/api/settings/integrations/test", dependencies=[Depends(require_permission("manage_admin"))])
    async def test_integration(req: IntegrationCredsRequest) -> dict:
        creds = secrets.get_integration_creds(req.tool)
        token = req.token.strip() or (creds.get("token") if creds else "")
        base_url = req.base_url.strip() or (creds.get("base_url") if creds else "")
        if not token:
            return {"tool": req.tool, "ok": False, "mode": "mock-adapter"}
        if base_url:
            import httpx
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.get(base_url, headers={"Authorization": f"Bearer {token}"})
                return {"tool": req.tool, "ok": resp.status_code < 500, "status_code": resp.status_code, "mode": "live"}
            except httpx.HTTPError as exc:
                return {"tool": req.tool, "ok": False, "error": str(exc), "mode": "live"}
        return {"tool": req.tool, "ok": True, "mode": "live"}

    @api.get("/api/settings/circuit-breakers")
    def get_breakers() -> CircuitBreakerConfig:
        return router.get_circuit_breakers()

    @api.put("/api/settings/circuit-breakers", dependencies=[Depends(require_permission("manage_admin"))])
    def update_breakers(cfg: CircuitBreakerConfig) -> CircuitBreakerConfig:
        return router.update_circuit_breakers(cfg)

    @api.get("/api/settings/environments")
    def get_environments() -> list[dict]:
        return [e.model_dump() for e in list_environments(engine)]

    @api.get("/api/settings/hardening")
    def get_hardening_status() -> dict:
        return hardening_store.status(runtime_sqlcipher_active=sqlcipher_runtime_active).model_dump()

    @api.put("/api/settings/hardening", dependencies=[Depends(require_permission("manage_admin"))])
    def update_hardening(cfg: dict) -> dict:
        current = hardening_store.load()
        merged = {
            "sqlcipher_profile_enabled": cfg.get("sqlcipher_profile_enabled", current.sqlcipher_profile_enabled),
            "dlp_profile": cfg.get("dlp_profile", current.dlp_profile),
            "retention_ttl_days": cfg.get("retention_ttl_days", current.retention_ttl_days),
        }
        if merged["sqlcipher_profile_enabled"]:
            if not sqlcipher_runtime_available():
                raise HTTPException(status_code=400, detail="SQLCipher profile requires pysqlcipher3 runtime.")
            if not os.getenv("SQLCIPHER_KEY", "").strip():
                raise HTTPException(status_code=400, detail="SQLCipher profile requires SQLCIPHER_KEY to be set.")
        if merged["dlp_profile"] == "presidio" and not presidio_analyzer_available():
            raise HTTPException(status_code=400, detail="Presidio runtime is unavailable; install presidio-analyzer and presidio-anonymizer first.")
        try:
            validated = HardeningConfig.model_validate(merged)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        saved = hardening_store.save(validated)
        return hardening_store.status(saved, runtime_sqlcipher_active=sqlcipher_runtime_active).model_dump()

    @api.post("/api/settings/environments", dependencies=[Depends(require_permission("manage_admin"))])
    def save_environment(profile: EnvironmentProfile) -> dict:
        try:
            saved = upsert_environment(engine, profile)
        except TargetNotAllowedError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"saved": True, "environment": saved.model_dump(), "environments": [e.model_dump() for e in list_environments(engine)]}

    @api.post("/api/settings/environments/{env_name}/default", dependencies=[Depends(require_permission("manage_admin"))])
    def make_default_environment(env_name: str) -> dict:
        updated = set_default_environment(engine, env_name)
        if updated is None:
            raise HTTPException(status_code=404, detail=f"Environment '{env_name}' not found")
        return {"default": updated.name, "environments": [e.model_dump() for e in list_environments(engine)]}

    @api.delete("/api/settings/environments/{env_name}", dependencies=[Depends(require_permission("manage_admin"))])
    def remove_environment(env_name: str) -> dict:
        try:
            deleted = delete_environment(engine, env_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Environment '{env_name}' not found")
        return {"deleted": True, "environments": [e.model_dump() for e in list_environments(engine)]}

    @api.post("/api/settings/environments/{env_name}/health")
    async def check_environment_health(env_name: str) -> dict:
        env = get_environment(engine, env_name)
        if env is None:
            raise HTTPException(status_code=404, detail=f"Environment '{env_name}' not found")
        health_path = env.health_path if env.health_path.startswith("/") else f"/{env.health_path}"
        health_url = f"{env.base_url.rstrip('/')}{health_path}"
        try:
            async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                resp = await client.get(health_url)
            return {"name": env.name, "url": health_url, "ok": resp.status_code < 400, "status_code": resp.status_code, "mode": "live"}
        except httpx.HTTPError as exc:
            if env.base_url.rstrip("/") == "http://localhost:8100":
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=sandbox_app),
                    base_url="http://localhost:8100",
                ) as local_client:
                    resp = await local_client.get(health_path)
                return {
                    "name": env.name,
                    "url": health_url,
                    "ok": resp.status_code < 400,
                    "status_code": resp.status_code,
                    "mode": "in-process-sandbox",
                }
            return {"name": env.name, "url": health_url, "ok": False, "error": str(exc), "mode": "live"}

    @api.get("/api/jira/issues")
    async def list_issues() -> list[dict]:
        if hasattr(jira, "list_issues"):
            try:
                return await jira.list_issues()
            except httpx.HTTPError:
                return list(getattr(jira, "issues", {}).values())
        return list(getattr(jira, "issues", {}).values())

    @api.get("/api/requirements")
    async def list_requirements() -> list[dict]:
        from sqlmodel import Session, select

        if hasattr(jira, "list_issues"):
            try:
                raw_issues = await jira.list_issues()
            except httpx.HTTPError:
                raw_issues = list(getattr(jira, "issues", {}).values())
        else:
            raw_issues = list(getattr(jira, "issues", {}).values())
        with Session(engine) as session:
            persisted = {r.jira_key: r for r in session.exec(select(Requirement)).all()}
        out: list[dict] = []
        for issue in raw_issues:
            key = issue["key"]
            row = persisted.get(key)
            out.append(
                {
                    **issue,
                    "persisted_status": row.status if row else issue.get("status", "planned"),
                    "invest_score": row.invest_score if row else None,
                    "version": row.version if row else 1,
                }
            )
        return out

    @api.post("/api/jira/issues", dependencies=[Depends(require_permission("steer"))])
    async def create_local_story(req: dict) -> dict:
        from sqlmodel import Session, select

        summary = str(req.get("summary", "")).strip()
        if not summary:
            raise HTTPException(status_code=400, detail="summary is required")
        key = str(req.get("key", "")).strip().upper() or f"LOCAL-{uuid4().hex[:4].upper()}"
        project = str(req.get("project", "")).strip().upper() or key.split("-")[0]
        description = str(req.get("description", summary)).strip() or summary
        acs = [str(a).strip() for a in (req.get("acceptance_criteria") or []) if str(a).strip()]
        issue = {
            "key": key,
            "project": project,
            "status": "To Do",
            "summary": summary,
            "description": description,
            "acceptance_criteria": acs,
            "comments": [],
            "sprint_id": req.get("sprint_id") or "sprint-24",
            "sprint_name": req.get("sprint_name") or "Sprint 24",
            "sprint_state": req.get("sprint_state") or "active",
            "assignee": str(req.get("assignee") or "Unassigned"),
        }
        if hasattr(jira, "issues") and isinstance(jira.issues, dict):
            jira.issues[key] = issue
        with Session(engine) as session:
            existing = session.exec(select(Requirement).where(Requirement.jira_key == key)).first()
            spec_hash = hashlib.sha256(json.dumps(issue, sort_keys=True).encode()).hexdigest()[:16]
            if existing is None:
                row = Requirement(
                    jira_key=key,
                    title=summary,
                    adf_raw_json=json.dumps(issue),
                    spec_hash=spec_hash,
                    status="planned",
                    invest_score=0,
                    sprint_id=issue["sprint_id"],
                    sprint_name=issue["sprint_name"],
                    sprint_state=issue["sprint_state"],
                    assignee=issue["assignee"],
                )
                session.add(row)
            else:
                existing.title = summary
                existing.adf_raw_json = json.dumps(issue)
                existing.spec_hash = spec_hash
                existing.version += 1
            session.commit()
        return issue

    @api.post("/api/requirements/{jira_key}/rerun-ambiguity", dependencies=[Depends(require_permission("steer"))])
    async def rerun_requirement_ambiguity(jira_key: str) -> dict:
        from sqlmodel import Session, select

        try:
            issue = await jira.get_issue(jira_key)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Requirement '{jira_key}' not found") from exc
        delivered = await jira.list_delivered_issues(issue["project"])
        report = audit_story_invest(issue, delivered)
        spec_hash = hashlib.sha256(json.dumps(issue, sort_keys=True).encode()).hexdigest()[:16]
        new_status = "ready" if report.proceed_recommended else "needs_po_clarification"
        with Session(engine) as session:
            row = session.exec(select(Requirement).where(Requirement.jira_key == jira_key)).first()
            if row is None:
                row = Requirement(
                    jira_key=jira_key,
                    title=issue.get("summary", jira_key),
                    adf_raw_json=json.dumps(issue),
                    spec_hash=spec_hash,
                    status=new_status,
                    invest_score=report.invest_score,
                )
            else:
                row.status = new_status
                row.invest_score = report.invest_score
                row.spec_hash = spec_hash
                row.version += 1
            session.add(row)
            session.commit()
            session.refresh(row)
        return {"jira_key": jira_key, "status": row.status, "invest_score": row.invest_score, "ambiguity_report": report.model_dump()}

    def _parse_expected_version(raw: Any) -> int | None:
        if raw is None:
            return None
        if isinstance(raw, bool) or not isinstance(raw, (int, str)):
            raise HTTPException(status_code=400, detail="expected_version must be an integer")
        try:
            return int(raw)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="expected_version must be an integer") from exc

    @api.post("/api/requirements/{jira_key}/status", dependencies=[Depends(require_permission("steer"))])
    async def update_requirement_status(jira_key: str, req: dict) -> dict:
        from sqlmodel import Session, select

        target_status = str(req.get("status", "")).strip().lower()
        allowed = {"active", "planned", "ready", "needs_po_clarification", "superseded", "removed"}
        if target_status not in allowed:
            raise HTTPException(status_code=400, detail=f"Invalid status '{target_status}'. Allowed: {sorted(allowed)}")
        expected_ver = _parse_expected_version(req.get("expected_version"))
        with Session(engine) as session:
            row = session.exec(select(Requirement).where(Requirement.jira_key == jira_key)).first()
            if row is None:
                try:
                    issue = await jira.get_issue(jira_key)
                except KeyError as exc:
                    raise HTTPException(status_code=404, detail=f"Requirement '{jira_key}' not found") from exc
                row = Requirement(
                    jira_key=jira_key,
                    title=issue.get("summary", jira_key),
                    adf_raw_json=json.dumps(issue),
                    spec_hash=hashlib.sha256(json.dumps(issue, sort_keys=True).encode()).hexdigest()[:16],
                    status=target_status,
                    invest_score=0,
                )
            else:
                if expected_ver is not None:
                    new_ver = update_with_occ(
                        session,
                        "requirements",
                        row.id,
                        expected_ver,
                        {"status": target_status},
                    )
                    session.refresh(row)
                    return {"jira_key": row.jira_key, "status": row.status, "version": new_ver, "current_version": new_ver}
                row.status = target_status
                row.version += 1
            session.add(row)
            session.commit()
            session.refresh(row)
        return {"jira_key": row.jira_key, "status": row.status, "version": row.version, "current_version": row.version}

    @api.post("/api/requirements/{jira_key}/comment", dependencies=[Depends(require_permission("steer"))])
    async def post_requirement_comment(jira_key: str, req: dict) -> dict:
        try:
            issue = await jira.get_issue(jira_key)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Requirement '{jira_key}' not found") from exc
        body = str(req.get("comment", "")).strip()
        if not body:
            delivered = await jira.list_delivered_issues(issue["project"])
            report = audit_story_invest(issue, delivered)
            questions = [f"- {item.question}" for item in report.items if item.question]
            body = (
                f"[QA Pipeline INVEST Audit] Score: {report.invest_score}/12 (Testable: {report.testable_score}/2). "
                + ("Clarifications needed before QA:\n" + "\n".join(questions) if questions else "Please add explicit, testable Acceptance Criteria.")
            )
        idem = f"req-comment:{jira_key}:{hashlib.sha256(body.encode()).hexdigest()[:12]}"
        enqueue_sync(engine, idem, "jira", "post_comment", {"jira_key": jira_key, "body": body})

        async def _send_comment(_row: Any) -> str:
            return await jira.post_comment(jira_key, body, idem)

        flushed = await flush_outbox(engine, _send_comment, idempotency_key=idem)
        comment_id = flushed[0].get("external_id") if flushed else ""
        return {"jira_key": jira_key, "comment_id": comment_id, "body": body}

    @api.post("/api/specs/openapi/analyze")
    async def analyze_openapi(payload: dict) -> dict:
        if "spec_url" in payload:
            try:
                summary = await load_openapi_from_url(payload["spec_url"])
                return summary.model_dump()
            except TargetNotAllowedError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        if "raw_spec" in payload:
            return parse_openapi_spec(payload["raw_spec"]).model_dump()
        raise HTTPException(status_code=400, detail="Provide spec_url or raw_spec")

    @api.get("/api/specs/openapi/diff-gate")
    async def openapi_diff_gate(env_name: str = "local-sandbox") -> dict:
        env = get_environment(engine, env_name)
        if env is None:
            raise HTTPException(status_code=404, detail=f"Environment '{env_name}' not found")
        return await run_openapi_breaking_gate(
            engine,
            env_name=env.name,
            target_url=env.base_url,
            fallback_app=sandbox_app,
        )

    @api.post("/api/pipeline/run")
    async def run_pipeline(req: RunRequest, actor_role: str = Depends(require_permission("run_pipeline"))) -> dict:
        if req.mode not in {"hitl", "autonomous"}:
            raise HTTPException(status_code=400, detail="Invalid mode. Use 'hitl' or 'autonomous'.")
        if req.mode == "autonomous" and actor_role not in {"release_lead", "admin"}:
            raise HTTPException(status_code=403, detail="Autonomous mode requires release_lead or admin role.")
        resolved_auth_persona = "standard_user"
        resolved_health_path = "/health"
        if req.env_name:
            env = get_environment(engine, req.env_name)
            if env is None:
                raise HTTPException(status_code=404, detail=f"Environment '{req.env_name}' not found")
            if req.target_url and req.target_url.rstrip("/") != env.base_url.rstrip("/"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Target URL '{req.target_url}' does not match environment '{env.name}' base_url '{env.base_url}'",
                )
            resolved_env_name = env.name
            resolved_target_url = env.base_url
            if env.health_path:
                resolved_health_path = env.health_path
            resolved_auth_persona = env.auth_persona
            resolved_flags = dict(env.feature_flags)
            resolved_is_prod = bool(env.is_prod)
        elif req.target_url:
            resolved_env_name = "custom"
            resolved_target_url = req.target_url
            resolved_flags = {}
            resolved_is_prod = False
        else:
            envs = list_environments(engine)
            default_env = next((e for e in envs if e.is_default), envs[0])
            resolved_env_name = default_env.name
            resolved_target_url = default_env.base_url
            resolved_auth_persona = default_env.auth_persona
            resolved_health_path = default_env.health_path or "/health"
            resolved_flags = dict(default_env.feature_flags)
            resolved_is_prod = bool(default_env.is_prod)

        try:
            validate_mutation_target(resolved_target_url, is_prod=resolved_is_prod)
        except TargetNotAllowedError as exc:
            raise HTTPException(status_code=403 if resolved_is_prod else 400, detail=str(exc)) from exc

        run_id = f"run-{uuid4().hex[:8]}"
        preflight = await run_preflight_canary(
            target_url=resolved_target_url,
            env_name=resolved_env_name,
            health_path=resolved_health_path,
            auth_persona=resolved_auth_persona,
            fallback_app=sandbox_app,
        )
        if preflight["status"] != "ok":
            if (
                preflight.get("reason_code") == "HEALTH_CHECK_UNREACHABLE"
                and req.target_url
                and not req.env_name
            ):
                raise HTTPException(
                    status_code=502,
                    detail=f"Target unreachable ({resolved_target_url}): {preflight['health'].get('error', preflight['reason'])}",
                )
            blocked = {
                "run_id": run_id,
                "jira_key": req.jira_key,
                "status": "ENV_BLOCKED",
                "env_name": resolved_env_name,
                "target_url": resolved_target_url,
                "feature_flags": resolved_flags,
                "reason": preflight["reason"],
                "preflight": preflight,
                "defect_drafts": [],
                "execution_results": [],
            }
            run_store[run_id] = blocked
            upsert_execution_plan(
                engine,
                run_id,
                req.jira_key,
                phase="blocked",
                goal=f"Run pipeline for {req.jira_key} on {resolved_env_name}",
                assumptions=[f"target_url={resolved_target_url}", f"mode={req.mode}"],
                open_questions=[],
                steps=[{"step_id": "preflight", "title": "Environment/auth preflight", "state": "blocked"}],
                decisions=[{"type": "preflight", "result": preflight}],
                status="ENV_BLOCKED",
            )
            log_decision(
                engine,
                run_id=run_id,
                jira_key=req.jira_key,
                commit_sha="local",
                category="pipeline_status",
                decision="ENV_BLOCKED",
                rationale=preflight["reason"],
                owner="system",
            )
            return blocked

        openapi_gate = await run_openapi_breaking_gate(
            engine,
            env_name=resolved_env_name,
            target_url=resolved_target_url,
            fallback_app=sandbox_app,
        )
        breaker_cfg = router.get_circuit_breakers()
        autonomous_verification_reasons: list[str] = []
        autonomous_writes_verified = False
        if req.mode == "autonomous":
            if not req.autonomous_external_writes_enabled:
                autonomous_verification_reasons.append("autonomous_external_writes_disabled")
            if actor_role not in {"release_lead", "admin"}:
                autonomous_verification_reasons.append("actor_role_not_permitted")
            if preflight.get("status") != "ok":
                autonomous_verification_reasons.append("preflight_failed")
            if openapi_gate.get("status") == "blocked":
                autonomous_verification_reasons.append("openapi_gate_blocked")
            if breaker_cfg.require_hitl_on_sync:
                autonomous_verification_reasons.append("require_hitl_on_sync_enabled")
            autonomous_writes_verified = len(autonomous_verification_reasons) == 0
        if openapi_gate["status"] == "blocked":
            blocked = {
                "run_id": run_id,
                "jira_key": req.jira_key,
                "status": "ENV_BLOCKED",
                "env_name": resolved_env_name,
                "target_url": resolved_target_url,
                "feature_flags": resolved_flags,
                "reason": openapi_gate["reason"],
                "preflight": preflight,
                "openapi_gate": openapi_gate,
                "autonomous_write_guard": {
                    "mode": req.mode,
                    "external_writes_enabled": bool(req.autonomous_external_writes_enabled),
                    "external_writes_verified": autonomous_writes_verified,
                    "external_writes_performed": False,
                    "reasons": autonomous_verification_reasons,
                },
                "defect_drafts": [],
                "execution_results": [],
            }
            run_store[run_id] = blocked
            upsert_execution_plan(
                engine,
                run_id,
                req.jira_key,
                phase="blocked",
                goal=f"Run pipeline for {req.jira_key} on {resolved_env_name}",
                assumptions=[f"target_url={resolved_target_url}", f"mode={req.mode}"],
                open_questions=[],
                steps=[{"step_id": "openapi_gate", "title": "Breaking contract gate", "state": "blocked"}],
                decisions=[{"type": "openapi_gate", "result": openapi_gate}],
                status="ENV_BLOCKED",
            )
            log_decision(
                engine,
                run_id=run_id,
                jira_key=req.jira_key,
                commit_sha="local",
                category="pipeline_status",
                decision="ENV_BLOCKED",
                rationale=openapi_gate["reason"],
                owner="system",
            )
            return blocked

        plan_seed = plan_seed_from_plan_md(base / "PLAN.md", phase_hint="risk test plan")
        upsert_execution_plan(
            engine,
            run_id,
            req.jira_key,
            phase="ingest",
            goal=f"Run pipeline for {req.jira_key} on {resolved_env_name}",
            assumptions=[f"target_url={resolved_target_url}", f"mode={req.mode}"],
            open_questions=[],
            steps=[
                {"step_id": "ingest", "title": "Ingest requirement", "state": "pending"},
                {"step_id": "ambiguity", "title": "Audit ambiguity", "state": "pending"},
                {"step_id": "risk_plan", "title": "Build risk-based plan", "state": "pending"},
                {"step_id": "explore", "title": "Explore AUT", "state": "pending"},
                {"step_id": "generate", "title": "Generate tests", "state": "pending"},
                {"step_id": "execute_5x5", "title": "Execute tests", "state": "pending"},
                {"step_id": "triage", "title": "Draft defects", "state": "pending"},
            ],
            decisions=[{"type": "roadmap_seed", "excerpt": plan_seed.get("excerpt", "")[:1200]}],
            status="running",
        )
        active_llm_key = next(
            (secrets.get_provider_key(p) for p in ("openrouter", "openai", "anthropic", "gemini", "9router") if secrets.get_provider_key(p)),
            None,
        )
        default_aut_root = (base / "sandbox_app") if (base / "sandbox_app").exists() else None
        graph = build_pipeline_graph(
            jira,
            tm,
            sandbox_app,
            checkpoint_db_path=base / "checkpoints.db",
            artifact_root=base / "artifacts",
            llm_api_key=active_llm_key,
            aut_code_root=default_aut_root,
            engine=engine,
        )
        try:
            out = await graph.ainvoke(
                {
                    "run_id": run_id,
                    "jira_key": req.jira_key,
                    "target_url": resolved_target_url,
                    "env_name": resolved_env_name,
                    "feature_flags": resolved_flags,
                    "mode": req.mode,
                    "autonomous_external_writes_enabled": req.autonomous_external_writes_enabled,
                    "autonomous_external_writes_verified": autonomous_writes_verified,
                    "autonomous_verification_reasons": autonomous_verification_reasons,
                    "steering": req.steering.model_dump() if req.steering else None,
                },
                config={"configurable": {"thread_id": run_id}},
            )
        except GenerationPayloadError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except (ConnectionError, OSError, httpx.HTTPError) as exc:
            raise HTTPException(status_code=502, detail=f"Target unreachable ({resolved_target_url}): {exc}") from exc
        finally:
            await graph.checkpointer.conn.close()

        out["preflight"] = preflight
        out["openapi_gate"] = openapi_gate
        run_store[run_id] = out
        persist_pipeline_traceability(engine, out)
        compact_exec = out.get("compact_execution_summary") or []
        compact_defects = out.get("compact_defect_summary") or []
        upsert_execution_plan(
            engine,
            run_id,
            req.jira_key,
            phase="completed",
            goal=f"Run pipeline for {req.jira_key} on {resolved_env_name}",
            assumptions=[f"target_url={resolved_target_url}", f"mode={req.mode}"],
            open_questions=[],
            steps=[
                {"step_id": "triage", "title": "Draft defects", "state": "done"},
            ],
            decisions=[{"type": "compact_execution_summary", "items": compact_exec[:25]}, {"type": "compact_defect_summary", "items": compact_defects[:25]}],
            status=out.get("status", "completed"),
        )
        log_decision(
            engine,
            run_id=run_id,
            jira_key=req.jira_key,
            commit_sha=out.get("commit_sha", "local"),
            category="pipeline_status",
            decision=str(out.get("status", "completed")),
            rationale="Pipeline run completed and persisted.",
            owner="system",
        )
        if req.mode == "autonomous":
            guard = out.get("autonomous_write_guard") or {}
            reasons = guard.get("reasons") or []
            log_decision(
                engine,
                run_id=run_id,
                jira_key=req.jira_key,
                commit_sha=out.get("commit_sha", "local"),
                category="autonomous_write_guard",
                decision="verified" if guard.get("external_writes_verified") else "blocked",
                rationale="Autonomous external write verification gate evaluated.",
                owner="system",
                alternatives=[str(r) for r in reasons],
            )

        if req.include_nfr and out.get("status") != "needs_po_clarification":
            selected = _validate_nfr_workers(req.nfr_workers)
            nfr_run_id = f"nfr-{uuid4().hex[:8]}"
            art_dir = base / "artifacts" / nfr_run_id
            sec = (
                await run_security_scan(resolved_target_url, resolved_env_name, fallback_app=sandbox_app, artifact_dir=art_dir)
                if "security" in selected
                else None
            )
            perf = (
                await run_performance_probe(resolved_target_url, resolved_env_name, fallback_app=sandbox_app, artifact_dir=art_dir)
                if "performance" in selected
                else None
            )
            ux = (
                await run_ux_audit(resolved_target_url, resolved_env_name, fallback_app=sandbox_app)
                if "usability" in selected
                else None
            )
            ran_parts = [part for part in (sec, perf, ux) if part is not None]
            nfr_report = NfrSuiteReport(
                run_id=nfr_run_id,
                target_url=resolved_target_url,
                env_name=resolved_env_name,
                security=sec,
                performance=perf,
                usability=ux,
                overall_passed=bool(ran_parts) and all(part.passed for part in ran_parts),
            ).model_dump()
            save_nfr_report(engine, nfr_report, source_run_id=run_id)
            out["nfr_report"] = nfr_report
            out["nfr_workers"] = list(req.nfr_workers)
            log_decision(
                engine,
                run_id=run_id,
                jira_key=req.jira_key,
                commit_sha=out.get("commit_sha", "local"),
                category="nfr_gate",
                decision="passed" if nfr_report.get("overall_passed") else "failed",
                rationale=f"NFR workers: {', '.join(req.nfr_workers)}",
                owner="system",
            )

        return out

    @api.post("/api/pipeline/{run_id}/steer", dependencies=[Depends(require_permission("steer"))])
    async def steer_run(run_id: str, steering: HumanSteeringEvent, actor_role: str = Depends(require_permission("run_pipeline"))) -> dict:
        if run_id not in run_store:
            raise HTTPException(status_code=404, detail="Run not found")
        prev = run_store[run_id]
        prev_env = prev.get("env_name")
        req = RunRequest(
            jira_key=prev["jira_key"],
            target_url=prev["target_url"],
            env_name=prev_env if prev_env and prev_env != "custom" else None,
            mode=prev.get("mode", "hitl"),
            autonomous_external_writes_enabled=bool(prev.get("autonomous_external_writes_enabled")),
            include_nfr=bool(prev.get("nfr_report")),
            nfr_workers=prev.get("nfr_workers", ["security", "performance", "usability"]),
            steering=steering,
        )
        log_decision(
            engine,
            run_id=run_id,
            jira_key=prev["jira_key"],
            commit_sha=prev.get("commit_sha", "local"),
            category="steering",
            decision=f"checkpoint:{steering.checkpoint}",
            rationale="User steering event applied.",
            owner=steering.actor_id,
            alternatives=[f"edge_case_prompts={len(steering.edge_case_prompts)}", f"added_jira_keys={len(steering.added_jira_keys)}"],
        )
        return await run_pipeline(req, actor_role=actor_role)

    def _validate_rejection_payload(req: DefectDecisionRequest) -> str | None:
        if req.rejection_tag is not None:
            tag = req.rejection_tag.strip().lower()
            if tag not in REJECTION_TAGS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid rejection_tag '{req.rejection_tag}'. Allowed: {sorted(REJECTION_TAGS)}",
                )
            if tag == "other" and not (req.rejection_reason or "").strip():
                raise HTTPException(
                    status_code=400,
                    detail="rejection_reason is required when rejection_tag is 'other'.",
                )
            return tag
        return None

    @api.post("/api/pipeline/{run_id}/defects/{idempotency_key}/decide", dependencies=[Depends(require_permission("approve_defect"))])
    async def decide_defect(run_id: str, idempotency_key: str, req: DefectDecisionRequest) -> dict:
        if run_id not in run_store:
            raise HTTPException(status_code=404, detail="Run not found")
        tag = _validate_rejection_payload(req)
        run_data = run_store[run_id]
        for draft in run_data.get("defect_drafts", []):
            if draft["idempotency_key"] == idempotency_key:
                from sqlmodel import Session, select

                from packages.core.models import Defect

                # 1) Enforce OCC BEFORE any external/persistent side effects
                current_version = 1
                with Session(engine) as session:
                    db_def = session.exec(select(Defect).where(Defect.idempotency_key == idempotency_key)).first()
                    if db_def:
                        if req.expected_version is not None:
                            current_version = update_with_occ(
                                session,
                                "defects",
                                db_def.id,
                                int(req.expected_version),
                                {
                                    "approval_status": req.decision,
                                    "approved_by": req.actor_id,
                                    "rejection_reason": req.rejection_reason,
                                },
                            )
                        else:
                            db_def.approval_status = req.decision
                            db_def.approved_by = req.actor_id
                            db_def.rejection_reason = req.rejection_reason
                            db_def.version += 1
                            session.commit()
                            current_version = db_def.version
                    else:
                        actual_ver = int(draft.get("version", 1))
                        if req.expected_version is not None and int(req.expected_version) != actual_ver:
                            raise ConcurrencyConflictError(
                                f"OCC conflict on defect_drafts({idempotency_key}) expected version={req.expected_version}, actual={actual_ver}",
                                entity="defect_drafts",
                                record_id=idempotency_key,
                                expected_version=int(req.expected_version),
                                actual_version=actual_ver,
                            )
                        current_version = actual_ver + 1

                # 2) Execute side effects only after OCC succeeds
                draft["version"] = current_version
                draft["approval_status"] = req.decision
                if req.decision == "approved":
                    enqueue_sync(engine, idempotency_key, "jira", "create_defect", draft)
                    flushed = await flush_outbox(
                        engine,
                        lambda row: jira.create_defect(DefectDraft.model_validate_json(row.payload_json)),
                        idempotency_key=idempotency_key,
                    )
                    matched = next((r for r in flushed if r.get("idempotency_key") == idempotency_key), None)
                    if matched and matched.get("external_id"):
                        draft["external_bug_key"] = matched["external_id"]
                else:
                    draft["rejection_reason"] = req.rejection_reason
                    if tag:
                        draft["rejection_tag"] = tag
                    if tag or (req.rejection_reason or "").strip():
                        record_learning_candidate(
                            engine,
                            service_scope=run_data.get("jira_key", ""),
                            run_id=run_id,
                            jira_key=run_data.get("jira_key", ""),
                            rejection_tag=tag or "other",
                            rationale=req.rejection_reason or f"Rejected defect {idempotency_key}",
                            actor_id=req.actor_id,
                            entity_type="defect",
                            entity_key=idempotency_key,
                        )
                log_decision(
                    engine,
                    run_id=run_id,
                    jira_key=run_data.get("jira_key", ""),
                    commit_sha=run_data.get("commit_sha", "local"),
                    category="defect_decision",
                    decision=req.decision,
                    rationale=req.rejection_reason or "Defect decision applied.",
                    owner=req.actor_id,
                    alternatives=[idempotency_key],
                )
                return {**draft, "current_version": current_version}
        raise HTTPException(status_code=404, detail="DefectDraft not found")

    @api.post("/api/pipeline/{run_id}/heals/{test_id}/decide", dependencies=[Depends(require_permission("approve_defect"))])
    def decide_heal(run_id: str, test_id: str, req: DefectDecisionRequest) -> dict:
        if run_id not in run_store:
            raise HTTPException(status_code=404, detail="Run not found")
        tag = _validate_rejection_payload(req)
        run_data = run_store[run_id]
        for heal in run_data.get("heal_proposals", []):
            if heal["test_id"] == test_id:
                if req.decision == "approved" and not heal.get("anti_weakening_passed", True):
                    raise HTTPException(status_code=400, detail="Cannot approve heal that failed anti-weakening gate")
                actual_ver = int(heal.get("version", 1))
                if req.expected_version is not None and int(req.expected_version) != actual_ver:
                    from sqlmodel import Session

                    from packages.core.models import ConcurrencyEventRow

                    with Session(engine) as session:
                        session.add(
                            ConcurrencyEventRow(
                                event_type="occ_conflict",
                                entity="heal_proposals",
                                record_id=test_id,
                                detail=f"expected={req.expected_version}, actual={actual_ver}",
                            )
                        )
                        session.commit()
                    raise ConcurrencyConflictError(
                        f"OCC conflict on heal_proposals({test_id}) expected version={req.expected_version}, actual={actual_ver}",
                        entity="heal_proposals",
                        record_id=test_id,
                        expected_version=int(req.expected_version),
                        actual_version=actual_ver,
                    )
                new_ver = actual_ver + 1
                heal["version"] = new_ver
                heal["approval_status"] = req.decision
                if req.decision == "rejected" and (tag or (req.rejection_reason or "").strip()):
                    record_learning_candidate(
                        engine,
                        service_scope=run_data.get("jira_key", ""),
                        run_id=run_id,
                        jira_key=run_data.get("jira_key", ""),
                        rejection_tag=tag or "other",
                        rationale=req.rejection_reason or f"Rejected heal {test_id}",
                        actor_id=req.actor_id,
                        entity_type="heal",
                        entity_key=test_id,
                    )
                log_decision(
                    engine,
                    run_id=run_id,
                    jira_key=run_data.get("jira_key", ""),
                    commit_sha=run_data.get("commit_sha", "local"),
                    category="heal_decision",
                    decision=req.decision,
                    rationale=req.rejection_reason or "Heal decision applied.",
                    owner=req.actor_id,
                    alternatives=[test_id],
                )
                return {**heal, "current_version": new_ver}
        raise HTTPException(status_code=404, detail="SelfHealProposal not found")

    @api.get("/api/defects", dependencies=[Depends(require_permission("read"))])
    def list_defects(jira_key: str | None = None) -> dict:
        from sqlmodel import Session, select

        from packages.core.models import (
            Defect,
            Requirement,
            SyncOutbox,
            TestCase,
            TestRun,
        )

        with Session(engine) as session:
            drafts_q = select(DefectDraftItem).order_by(DefectDraftItem.updated_at.desc())
            if jira_key:
                drafts_q = drafts_q.where(DefectDraftItem.jira_key == jira_key)
            drafts = session.exec(drafts_q).all()

            req_by_id = {r.id: r for r in session.exec(select(Requirement)).all()}
            test_by_id = {t.id: t for t in session.exec(select(TestCase)).all()}
            run_by_id = {r.id: r for r in session.exec(select(TestRun)).all()}
            logged_rows = session.exec(select(Defect).order_by(Defect.id)).all()

            logged: list[dict[str, Any]] = []
            for row in logged_rows:
                tr = run_by_id.get(row.run_id)
                tc = test_by_id.get(tr.test_id) if tr else None
                req = req_by_id.get(tc.requirement_id) if tc else None
                if jira_key and (req is None or req.jira_key != jira_key):
                    continue
                payload: dict[str, Any] = {}
                if row.jira_draft_json:
                    try:
                        payload = json.loads(row.jira_draft_json)
                    except json.JSONDecodeError:
                        payload = {}
                logged.append(
                    {
                        "id": row.id,
                        "jira_key": req.jira_key if req else "",
                        "summary": payload.get("summary", row.cluster_signature),
                        "classification": row.classification,
                        "status": row.approval_status,
                        "external_bug_key": payload.get("external_bug_key"),
                        "evidence_paths": [p for p in (row.evidence_bundle_path or "").split(",") if p],
                    }
                )

            outbox_q = select(SyncOutbox).where(
                SyncOutbox.target_system == "jira",
                SyncOutbox.operation == "create_defect",
                SyncOutbox.status.in_(["pending", "failed", "dead_letter"]),  # type: ignore[attr-defined]
            )
            queued = [
                {
                    "idempotency_key": o.idempotency_key,
                    "status": o.status,
                    "attempts": o.attempts,
                    "last_error": o.last_error,
                }
                for o in session.exec(outbox_q).all()
            ]

        return {
            "drafts": [
                {
                    "id": d.id,
                    "jira_key": d.jira_key,
                    "summary": d.summary,
                    "description": d.description,
                    "expected_behavior": d.expected_behavior,
                    "actual_behavior": d.actual_behavior,
                    "evidence_paths": json.loads(d.evidence_json or "[]"),
                    "classification": d.classification,
                    "status": d.status,
                    "external_bug_key": d.external_bug_key,
                    "last_error": d.last_error,
                    "updated_at": d.updated_at.isoformat(),
                }
                for d in drafts
            ],
            "logged": logged,
            "queued": queued,
        }

    @api.post("/api/defects/drafts", dependencies=[Depends(require_permission("steer"))])
    def upsert_defect_draft(req: DefectDraftUpsertRequest) -> dict:
        from sqlmodel import Session

        now = datetime.now(timezone.utc)
        with Session(engine) as session:
            row = session.get(DefectDraftItem, req.id) if req.id else None
            if row is None:
                row = DefectDraftItem(
                    jira_key=req.jira_key.strip(),
                    summary=req.summary.strip(),
                    description=req.description.strip(),
                    expected_behavior=req.expected_behavior.strip(),
                    actual_behavior=req.actual_behavior.strip(),
                    evidence_json=json.dumps(req.evidence_paths),
                    classification=req.classification.strip() or "product_bug",
                    created_by=req.actor_id,
                    status="draft",
                )
                session.add(row)
            else:
                row.jira_key = req.jira_key.strip()
                row.summary = req.summary.strip()
                row.description = req.description.strip()
                row.expected_behavior = req.expected_behavior.strip()
                row.actual_behavior = req.actual_behavior.strip()
                row.evidence_json = json.dumps(req.evidence_paths)
                row.classification = req.classification.strip() or row.classification
                if row.status == "failed":
                    row.status = "draft"
                    row.last_error = None
                row.updated_at = now
                session.add(row)
            session.commit()
            session.refresh(row)
        return {"id": row.id, "jira_key": row.jira_key, "status": row.status, "updated_at": row.updated_at.isoformat()}

    @api.post("/api/defects/drafts/{draft_id}/log", dependencies=[Depends(require_permission("approve_defect"))])
    async def log_defect_draft(draft_id: str, req: DefectDraftLogRequest) -> dict:
        from sqlmodel import Session, select

        from packages.core.models import SyncOutbox

        draft_payload: dict[str, Any] | None = None
        idempotency_key = ""
        with Session(engine) as session:
            row = session.get(DefectDraftItem, draft_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Defect draft not found")
            if row.status == "logged" and row.external_bug_key:
                return {"id": row.id, "status": row.status, "external_bug_key": row.external_bug_key, "queued": False}
            idempotency_key = row.idempotency_key or build_idempotency_key(
                "jira",
                "create_defect",
                row.id,
                {
                    "jira_key": row.jira_key,
                    "summary": row.summary,
                    "expected": row.expected_behavior,
                    "actual": row.actual_behavior,
                    "classification": row.classification,
                },
            )
            row.idempotency_key = idempotency_key
            row.status = "queued"
            row.last_error = None
            row.updated_at = datetime.now(timezone.utc)
            session.add(row)
            session.commit()
            draft_payload = {
                "classification": row.classification,
                "summary": row.summary,
                "description": row.description,
                "expected_behavior": row.expected_behavior,
                "actual_behavior": row.actual_behavior,
                "evidence_paths": json.loads(row.evidence_json or "[]"),
            }

        if draft_payload is None:
            raise HTTPException(status_code=500, detail="Unable to prepare defect draft payload")
        payload = DefectDraft(
            idempotency_key=idempotency_key,
            cluster_signature=f"manual:{draft_id}",
            classification=draft_payload["classification"] if draft_payload["classification"] in {"product_bug", "flake", "env_issue"} else "product_bug",
            summary=draft_payload["summary"],
            repro_steps=[line.strip() for line in str(draft_payload["description"]).splitlines() if line.strip()],
            expected_behavior=draft_payload["expected_behavior"] or "Expected behavior not provided.",
            actual_behavior=draft_payload["actual_behavior"] or "Actual behavior not provided.",
            evidence_paths=draft_payload["evidence_paths"],
        ).model_dump()
        enqueue_sync(engine, idempotency_key, "jira", "create_defect", payload, semantic_key=f"manual-defect:{draft_id}")

        async def _send_create_defect(outbox_row: Any) -> str:
            return await jira.create_defect(DefectDraft.model_validate_json(outbox_row.payload_json))

        results = await flush_outbox(engine, _send_create_defect, operation="create_defect", idempotency_key=idempotency_key)
        result = results[0] if results else {"status": "pending"}

        with Session(engine) as session:
            row = session.get(DefectDraftItem, draft_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Defect draft not found")
            if result.get("status") == "sent":
                row.status = "logged"
                row.external_bug_key = str(result.get("external_id") or "")
                row.last_error = None
            else:
                outbox_row = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == idempotency_key)).first()
                row.status = "queued"
                row.last_error = outbox_row.last_error if outbox_row else str(result.get("error", "Connector unavailable"))
            row.updated_at = datetime.now(timezone.utc)
            session.add(row)
            session.commit()
            session.refresh(row)
            queued_row = session.exec(select(SyncOutbox).where(SyncOutbox.idempotency_key == idempotency_key)).first()

        return {
            "id": row.id,
            "status": row.status,
            "external_bug_key": row.external_bug_key,
            "queued": row.status != "logged",
            "warning": row.last_error if row.status != "logged" else "",
            "queue_status": queued_row.status if queued_row else "unknown",
        }

    @api.get("/api/traceability")
    def get_traceability() -> dict:
        graph_data = get_traceability_graph(engine)
        graph_data["synced_bugs"] = getattr(jira, "defects", {})
        return graph_data

    @api.post("/api/code-graph/query")
    def query_code_graph_endpoint(req: CodeGraphQueryRequest) -> dict:
        symbols = [s.strip() for s in req.symbols if s.strip()]
        if not symbols:
            raise HTTPException(status_code=400, detail="At least one symbol is required.")
        if len(symbols) > 64:
            raise HTTPException(status_code=413, detail="Too many symbols. Max allowed is 64.")
        too_long = next((s for s in symbols if len(s) > 160), None)
        if too_long:
            raise HTTPException(status_code=413, detail="Symbol length exceeds 160 characters.")
        try:
            return query_code_graph(
                engine,
                base,
                symbols=symbols,
                max_depth=req.max_depth,
                refresh=req.refresh,
                prefer_live_mcp=req.prefer_live_mcp,
            )
        except CodeGraphRefreshError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except CodeGraphQueryError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @api.get("/api/release/check")
    def release_check(version: str = "v1.0") -> dict:
        report = evaluate_release_readiness(engine, version, waivers=waivers_store, artifact_dir=base / "artifacts")
        return report.model_dump()

    @api.post("/api/release/waivers", dependencies=[Depends(require_permission("sign_waiver"))])
    def sign_waiver(waiver: ReleaseWaiver) -> dict:
        waivers_store.append(waiver)
        return waiver.model_dump()

    @api.post("/api/stories/split")
    def split_story(issue: dict) -> list[dict]:
        return [s.model_dump() for s in propose_story_split(issue)]

    @api.get("/api/dashboard")
    async def get_dashboard(version: str = "v1.0", window: str = "all") -> dict:
        if window not in {"24h", "7d", "all"}:
            raise HTTPException(status_code=400, detail="Invalid window. Use '24h', '7d', or 'all'.")
        active_sprint_readiness: dict[str, Any] | None = None
        try:
            sprints = await jira.list_sprints()
            active_sp = next((s for s in sprints if str(s.get("state", "")).lower() == "active"), None)
            if active_sp:
                active_sprint_readiness = await compute_sprint_readiness(engine, jira, str(active_sp["id"]))
        except Exception:  # noqa: BLE001
            active_sprint_readiness = None
        return build_dashboard_payload(
            engine,
            version=version,
            window=window,
            waivers=waivers_store,
            artifact_dir=base / "artifacts",
            configured_providers=sum(1 for p in secrets.list_masked_providers() if p["configured"]),
            configured_integrations=sum(1 for i in secrets.list_masked_integrations() if i["configured"]),
            circuit_breakers=router.get_circuit_breakers().model_dump(),
            active_sprint_readiness=active_sprint_readiness,
        )

    @api.get("/api/planning/current", dependencies=[Depends(require_permission("run_pipeline"))])
    def get_current_planning(run_id: str) -> dict | None:
        return get_execution_plan(engine, run_id)

    @api.post("/api/planning/update", dependencies=[Depends(require_permission("run_pipeline"))])
    def update_planning(req: PlanningUpdateRequest) -> dict:
        plan = upsert_execution_plan(
            engine,
            req.run_id,
            req.jira_key,
            phase=req.phase,
            goal=req.goal,
            assumptions=req.assumptions,
            open_questions=req.open_questions,
            steps=req.steps,
            decisions=req.decisions,
            status=req.status,
        )
        return plan

    @api.get("/api/decisions", dependencies=[Depends(require_permission("read"))])
    def get_decision_log(jira_key: str | None = None, run_id: str | None = None, active_only: bool = False) -> list[dict]:
        return list_decisions(engine, jira_key=jira_key, run_id=run_id, active_only=active_only)

    @api.post("/api/nfr/run", dependencies=[Depends(require_permission("run_pipeline"))])
    async def run_nfr_suite(req: NfrRunRequest) -> dict:
        selected = _validate_nfr_workers(req.workers)
        env_health_path: str | None = None
        if req.env_name:
            env = get_environment(engine, req.env_name)
            if env is None:
                raise HTTPException(status_code=404, detail=f"Environment '{req.env_name}' not found")
            if req.target_url and req.target_url.rstrip("/") != env.base_url.rstrip("/"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Target URL '{req.target_url}' does not match environment '{env.name}' base_url '{env.base_url}'",
                )
            resolved_env_name = env.name
            resolved_target_url = env.base_url
            if env.health_path and env.health_path != "/health":
                env_health_path = env.health_path
            resolved_is_prod = bool(env.is_prod)
        elif req.target_url:
            resolved_env_name = "custom"
            resolved_target_url = req.target_url
            resolved_is_prod = False
        else:
            envs = list_environments(engine)
            default_env = next((e for e in envs if e.is_default), envs[0])
            resolved_env_name = default_env.name
            resolved_target_url = default_env.base_url
            resolved_is_prod = bool(default_env.is_prod)

        try:
            validate_mutation_target(resolved_target_url, is_prod=resolved_is_prod)
        except TargetNotAllowedError as exc:
            raise HTTPException(status_code=403 if resolved_is_prod else 400, detail=str(exc)) from exc

        run_id = f"nfr-{uuid4().hex[:8]}"
        art_dir = base / "artifacts" / run_id
        try:
            sec = (
                await run_security_scan(resolved_target_url, resolved_env_name, fallback_app=sandbox_app, artifact_dir=art_dir)
                if "security" in selected
                else None
            )
            perf = (
                await run_performance_probe(
                    resolved_target_url,
                    resolved_env_name,
                    endpoints=[env_health_path] if env_health_path else None,
                    profile=req.perf_profile if req.perf_profile in {"smoke", "load", "stress", "soak"} else "smoke",  # type: ignore[arg-type]
                    soak_duration_minutes=req.soak_duration_minutes,
                    p50_budget_ms=req.p50_budget_ms,
                    p90_budget_ms=req.p90_budget_ms,
                    p95_budget_ms=req.p95_budget_ms,
                    p99_budget_ms=req.p99_budget_ms,
                    max_error_rate_pct=req.max_error_rate_pct,
                    min_rps=req.min_rps,
                    fallback_app=sandbox_app,
                    artifact_dir=art_dir,
                )
                if "performance" in selected
                else None
            )
            if perf is not None:
                perf = apply_performance_baseline(engine, perf)
            ux = (
                await run_ux_audit(resolved_target_url, resolved_env_name, fallback_app=sandbox_app)
                if "usability" in selected
                else None
            )
        except (ConnectionError, OSError, httpx.HTTPError) as exc:
            raise HTTPException(status_code=502, detail=f"Target unreachable ({resolved_target_url}): {exc}") from exc

        ran_parts = [part for part in (sec, perf, ux) if part is not None]
        overall = bool(ran_parts) and all(part.passed for part in ran_parts)
        report = NfrSuiteReport(
            run_id=run_id,
            target_url=resolved_target_url,
            env_name=resolved_env_name,
            security=sec,
            performance=perf,
            usability=ux,
            overall_passed=overall,
        ).model_dump()
        save_nfr_report(engine, report)
        return report

    @api.get("/api/nfr/latest")
    def get_latest_nfr() -> dict | None:
        return get_latest_nfr_report(engine)

    @api.post("/api/nfr/import", dependencies=[Depends(require_permission("run_pipeline"))])
    def import_nfr_results(req: NfrImportRequest) -> dict:
        _enforce_import_size_limits(req)
        resolved_env_name = "imported"
        resolved_target_url = req.target_url or "http://localhost:8100"
        if req.env_name:
            env = get_environment(engine, req.env_name)
            if env is None:
                raise HTTPException(status_code=404, detail=f"Environment '{req.env_name}' not found")
            resolved_env_name = env.name
            resolved_target_url = env.base_url

        sec = None
        perf = None
        ux = None

        prof = req.perf_profile if req.perf_profile in {"smoke", "load", "stress", "soak"} else "load"
        try:
            if req.format == "k6_json":
                if not req.payload:
                    raise HTTPException(status_code=400, detail="payload JSON is required for k6_json")
                perf = import_k6_summary(
                    req.payload,
                    resolved_env_name,
                    resolved_target_url,
                    req.p95_budget_ms,
                    profile=prof,  # type: ignore[arg-type]
                    p50_budget_ms=req.p50_budget_ms,
                    p90_budget_ms=req.p90_budget_ms,
                    p99_budget_ms=req.p99_budget_ms,
                    max_error_rate_pct=req.max_error_rate_pct,
                    min_rps=req.min_rps,
                )
            elif req.format == "jmeter":
                if not req.payload and not (req.raw_text and req.raw_text.strip()):
                    raise HTTPException(status_code=400, detail="payload (statistics.json) or raw_text (.jtl CSV) is required for jmeter")
                perf = import_jmeter_results(
                    payload=req.payload,
                    raw_text=req.raw_text,
                    env_name=resolved_env_name,
                    target_url=resolved_target_url,
                    p95_budget_ms=req.p95_budget_ms,
                    profile=prof,  # type: ignore[arg-type]
                    p50_budget_ms=req.p50_budget_ms,
                    p90_budget_ms=req.p90_budget_ms,
                    p99_budget_ms=req.p99_budget_ms,
                    max_error_rate_pct=req.max_error_rate_pct,
                    min_rps=req.min_rps,
                )
            elif req.format == "sarif":
                if not req.payload:
                    raise HTTPException(status_code=400, detail="payload JSON is required for sarif")
                sec = import_sarif_report(req.payload, resolved_env_name, resolved_target_url)
            else:
                raise HTTPException(status_code=400, detail=f"Unsupported import format '{req.format}'. Use 'k6_json', 'jmeter', or 'sarif'.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid NFR import payload: {exc}") from exc

        ran_parts = [part for part in (sec, perf, ux) if part is not None]
        if perf is not None:
            perf = apply_performance_baseline(engine, perf)
        overall = bool(ran_parts) and all(part.passed for part in ran_parts)
        report = NfrSuiteReport(
            run_id=f"nfr-imp-{uuid4().hex[:6]}",
            target_url=resolved_target_url,
            env_name=resolved_env_name,
            security=sec,
            performance=perf,
            usability=ux,
            overall_passed=overall,
        ).model_dump()
        save_nfr_report(engine, report)
        return report

    @api.post("/api/nfr/ux-deep/run", dependencies=[Depends(require_permission("run_pipeline"))])
    async def run_ux_deep_endpoint(req: UxDeepRunRequest) -> dict:
        flows = _validate_ux_deep_flows(req.flows)
        if req.env_name:
            env = get_environment(engine, req.env_name)
            if env is None:
                raise HTTPException(status_code=404, detail=f"Environment '{req.env_name}' not found")
            if req.target_url and req.target_url.rstrip("/") != env.base_url.rstrip("/"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Target URL '{req.target_url}' does not match environment '{env.name}' base_url '{env.base_url}'",
                )
            resolved_env_name = env.name
            resolved_target_url = env.base_url
            resolved_is_prod = bool(env.is_prod)
        elif req.target_url:
            resolved_env_name = "custom"
            resolved_target_url = req.target_url
            resolved_is_prod = False
        else:
            envs = list_environments(engine)
            default_env = next((e for e in envs if e.is_default), envs[0])
            resolved_env_name = default_env.name
            resolved_target_url = default_env.base_url
            resolved_is_prod = bool(default_env.is_prod)

        try:
            validate_mutation_target(resolved_target_url, is_prod=resolved_is_prod)
        except TargetNotAllowedError as exc:
            raise HTTPException(status_code=403 if resolved_is_prod else 400, detail=str(exc)) from exc

        run_id = f"uxdeep-{uuid4().hex[:8]}"
        art_dir = base / "artifacts" / run_id
        try:
            deep = await run_ux_deep_audit(
                target_url=resolved_target_url,
                env_name=resolved_env_name,
                fallback_app=sandbox_app,
                artifact_dir=art_dir,
                flows=flows,
                run_axe=req.run_axe,
                run_id=run_id,
            )
        except PlaywrightUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except (ConnectionError, OSError, httpx.HTTPError) as exc:
            raise HTTPException(status_code=502, detail=f"Target unreachable ({resolved_target_url}): {exc}") from exc

        report_dict = deep.model_dump()
        save_nfr_report(engine, {**report_dict, "kind": "ux_deep"})
        return report_dict

    @api.get("/api/nfr/ux-deep/latest")
    def get_latest_ux_deep() -> dict | None:
        return get_latest_ux_deep_report(engine)

    @api.get("/api/router/latest-trace")
    def get_router_latest_trace() -> dict | None:
        return get_latest_subagent_trace(engine)

    @api.post("/api/router/dry-run", dependencies=[Depends(require_permission("manage_admin"))])
    async def run_router_dry_run(req: RouterDryRunRequest) -> dict:
        registry = load_skill_registry()
        if req.selected_skills is not None:
            unknown = sorted(set(req.selected_skills) - set(registry.keys()))
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown skill(s): {', '.join(unknown)}")
            if not req.selected_skills:
                raise HTTPException(status_code=400, detail="selected_skills cannot be empty when provided")

        skill_graph = build_skill_router_graph(router=router, registry=registry)
        payload: dict[str, Any] = {
            "run_id": f"router-{uuid4().hex[:8]}",
            "task_input": req.task_input,
            "stage": req.stage,
            "env_name": "local-sandbox",
            "target_url": "http://localhost:8100",
        }
        if req.selected_skills:
            payload["selected_skills"] = [
                {"skill": name, "task": SubagentTask(objective=req.task_input).model_dump()}
                for name in req.selected_skills
            ]
        out = await skill_graph.ainvoke(payload)
        trace = out.get("run_trace")
        if trace:
            save_subagent_trace(engine, trace)
        return {"final_verdict": out.get("final_verdict", "passed"), "trace": trace}

    @api.post("/api/closed-loop/postmortem")
    def postmortem_escaped_defect(req: EscapedDefectRequest) -> dict:
        src = req.telemetry_source if req.telemetry_source in {"sentry", "datadog", "grafana", "jira"} else "sentry"
        report = analyze_escaped_defect(
            engine=engine,
            jira_key=req.jira_key,
            bug_summary=redact_dlp(req.bug_summary),
            error_signature=redact_dlp(req.error_signature),
            telemetry_source=src,  # type: ignore[arg-type]
            endpoint=req.endpoint,
            artifact_dir=base / "artifacts" / "postmortems",
        )
        return report.model_dump()

    @api.post("/api/closed-loop/spec-drift")
    async def check_spec_drift(req: SpecDriftRequest) -> dict:
        acs = req.acceptance_criteria
        if acs is None:
            issue = await jira.get_issue(req.jira_key)
            acs = issue.get("acceptance_criteria", [])

        paths = req.openapi_paths
        if paths is None:
            target = req.target_url or "http://localhost:8100"
            try:
                validate_target_url(target)
            except TargetNotAllowedError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if target.rstrip("/") == "http://localhost:8100":
                raw_schema = sandbox_app.openapi()
            else:
                async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                    resp = await client.get(f"{target.rstrip('/')}/openapi.json")
                    resp.raise_for_status()
                    raw_schema = resp.json()
            paths = {
                p: [m.lower() for m in ops.keys()]
                for p, ops in (raw_schema.get("paths") or {}).items()
                if isinstance(ops, dict)
            }

        report = detect_spec_drift(
            jira_key=req.jira_key,
            acceptance_criteria=acs,
            openapi_paths=paths,
            artifact_dir=base / "artifacts" / "spec_drift",
        )
        return report.model_dump()

    @api.post("/api/closed-loop/spec-drift/{jira_key}/decide", dependencies=[Depends(require_permission("approve_defect"))])
    async def decide_spec_drift_sync(jira_key: str, req: DefectDecisionRequest) -> dict:
        idempotency_key = f"spec-drift:{jira_key}"
        outbox_status = "rejected"
        if req.decision == "approved":
            enqueue_sync(
                engine,
                idempotency_key,
                "jira",
                "sync_spec_drift",
                {"jira_key": jira_key, "approved_by": req.actor_id},
            )
            async def _send_drift(_row: Any) -> str:
                return f"doc-sync-{jira_key}"

            await flush_outbox(engine, _send_drift, idempotency_key=idempotency_key)
            outbox_status = "enqueued_and_flushed"
        return {
            "jira_key": jira_key,
            "decision": req.decision,
            "actor_id": req.actor_id,
            "outbox_status": outbox_status,
        }

    tdm_fixtures: dict[str, list[dict]] = {}

    @api.get("/api/tdm/fixtures")
    def list_tdm_fixtures(jira_key: str | None = None) -> dict:
        if jira_key:
            items = tdm_fixtures.get(jira_key) or generate_fixtures_for_story(
                jira_key,
                getattr(jira, "issues", {}).get(jira_key),
                get_traceability_graph(engine).get("tests", []),
            )
            return {"personas": get_auth_persona_pool(), "fixtures": items}
        all_items: list[dict] = []
        for k, issue in getattr(jira, "issues", {}).items():
            all_items.extend(tdm_fixtures.get(k) or generate_fixtures_for_story(k, issue))
        return {"personas": get_auth_persona_pool(), "fixtures": all_items}

    @api.post("/api/tdm/fixtures/generate")
    async def generate_tdm_fixtures(req: dict) -> dict:
        jira_key = str(req.get("jira_key", "")).strip()
        if not jira_key:
            raise HTTPException(status_code=400, detail="jira_key is required")
        try:
            issue = await jira.get_issue(jira_key)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Requirement '{jira_key}' not found") from exc
        tests = get_traceability_graph(engine).get("tests", [])
        generated = generate_fixtures_for_story(jira_key, issue, tests)
        tdm_fixtures[jira_key] = generated
        return {"jira_key": jira_key, "fixtures": generated}

    @api.post("/api/release/publish", dependencies=[Depends(require_permission("sign_waiver"))])
    async def publish_release(req: dict) -> dict:
        version = str(req.get("version", "v1.0")).strip() or "v1.0"
        channels = req.get("channels") or ["confluence", "slack", "teams"]
        webhook_urls = req.get("webhook_urls") or {}
        report = evaluate_release_readiness(
            engine,
            release_version=version,
            waivers=waivers_store,
            artifact_dir=base / "artifacts",
        )
        return await publish_release_briefing(
            report,
            channels=[str(c) for c in channels],
            webhook_urls=webhook_urls if isinstance(webhook_urls, dict) else None,
            artifact_dir=base / "artifacts" / "release_briefings",
        )

    @api.post("/api/chatops/webhook")
    async def chatops_webhook(req: dict) -> dict:
        comment = str(req.get("comment", ""))
        cmd = parse_chatops_command(comment)
        if cmd is None:
            raise HTTPException(status_code=400, detail="No valid @qa-agent command found (use verify|heal|security|nfr)")
        env = get_environment(engine, cmd["env_name"])
        target = env.base_url if env else "http://localhost:8100"
        if cmd["action"] in {"security", "nfr"}:
            selected = ["nfr-security-auditor"] if cmd["action"] == "security" else ["nfr-security-auditor", "nfr-performance-k6"]
            router_graph = build_skill_router_graph(
                worker_executor=build_live_worker_executor(fallback_app=sandbox_app),
            )
            out = await router_graph.ainvoke(
                {
                    "run_id": f"chatops-{uuid4().hex[:8]}",
                    "task_input": comment,
                    "target_url": target,
                    "env_name": cmd["env_name"],
                    "selected_skills": [
                        {
                            "skill": s,
                            "task": {
                                "task_id": f"co-{s}",
                                "skill_name": s,
                                "objective": f"ChatOps {cmd['action']} check",
                                "target_url": target,
                                "env_name": cmd["env_name"],
                            },
                        }
                        for s in selected
                    ],
                }
            )
            return {
                "command": cmd,
                "verdict": out.get("final_verdict"),
                "reply_markdown": f"### QA ChatOps (`@{cmd['action']}`)\n- **Verdict:** `{out.get('final_verdict')}`\n- **Target:** `{target}`",
            }
        # verify or heal -> run pipeline on ticket
        run_id = f"chatops-{uuid4().hex[:8]}"
        graph = build_pipeline_graph(jira, tm, sandbox_app, checkpoint_db_path=base / "checkpoints.db", artifact_root=base / "artifacts")
        try:
            out = await graph.ainvoke(
                {"run_id": run_id, "jira_key": cmd["jira_key"], "target_url": target, "mode": "hitl"},
                config={"configurable": {"thread_id": run_id}},
            )
        except GenerationPayloadError as exc:
            out = {"status": "invalid_generation_payload", "error": str(exc)}
        finally:
            await graph.checkpointer.conn.close()
        reply = f"### QA ChatOps (`@{cmd['action']}` on `{cmd['jira_key']}`)\n- **Run:** `{run_id}`\n- **Status:** `{out.get('status')}`"
        pr_comment_id: str | None = None
        if req.get("pr_number") and "github" in ext_connectors:
            pr_comment_id = await ext_connectors["github"].post_pr_comment(int(req["pr_number"]), reply)
        elif req.get("mr_iid") and "gitlab" in ext_connectors:
            pr_comment_id = await ext_connectors["gitlab"].post_mr_comment(int(req["mr_iid"]), reply)
        return {
            "command": cmd,
            "run_id": run_id,
            "status": out.get("status"),
            "pr_comment_id": pr_comment_id,
            "reply_markdown": reply,
        }

    @api.post("/api/admin/retention/enforce", dependencies=[Depends(require_permission("manage_admin"))])
    def enforce_retention(req: dict) -> dict:
        try:
            ttl_days = int(req.get("ttl_days", hardening_store.load().retention_ttl_days))
            return enforce_artifact_retention(base / "artifacts", ttl_days=ttl_days)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid ttl_days: {exc}") from exc

    @api.get("/api/admin/outbox", dependencies=[Depends(require_permission("read"))])
    def list_outbox_items(status_filter: str | None = None) -> list[dict]:
        from sqlmodel import Session, select

        from packages.core.models import SyncOutbox

        with Session(engine) as session:
            stmt = select(SyncOutbox).order_by(SyncOutbox.created_at.desc())  # type: ignore[arg-type]
            if status_filter:
                stmt = stmt.where(SyncOutbox.status == status_filter)
            rows = session.exec(stmt).all()
            return [
                {
                    "id": r.id,
                    "idempotency_key": r.idempotency_key,
                    "semantic_key": r.semantic_key,
                    "external_id": r.external_id,
                    "target_system": r.target_system,
                    "operation": r.operation,
                    "status": r.status,
                    "attempts": r.attempts,
                    "last_error": r.last_error,
                }
                for r in rows
            ]

    @api.post("/api/admin/outbox/replay", dependencies=[Depends(require_permission("manage_admin"))])
    def replay_outbox_endpoint(req: dict | None = None) -> dict:
        idem = (req or {}).get("idempotency_key")
        replayed = replay_dead_letter_outbox(engine, idempotency_key=idem)
        return {"replayed_to_pending": replayed}

    @api.post("/api/nfr/performance/har-to-k6", dependencies=[Depends(require_permission("run_pipeline"))])
    def convert_har_to_k6(req: dict) -> dict:
        target = str(req.get("target_url", "http://localhost:8100"))
        try:
            validate_target_url(target)
        except TargetNotAllowedError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        har_data = req.get("har") or {}
        p95 = float(req.get("p95_budget_ms", 250.0))
        out_path = base / "artifacts" / f"har_k6_{uuid4().hex[:6]}.js"
        script = har_to_k6_script(har_data, target, out_path, p95_budget_ms=p95)
        return {"k6_script_path": str(out_path), "k6_script_content": script}

    @api.post("/api/campaigns", dependencies=[Depends(require_permission("run_pipeline"))])
    def create_campaign(req: dict) -> dict:
        from sqlmodel import Session

        name = str(req.get("name", "")).strip()
        if not name:
            raise HTTPException(status_code=400, detail="Campaign name is required")
        ctype = str(req.get("campaign_type", "sprint_end")).strip()
        if ctype not in {"sprint_end", "release_end", "ad_hoc"}:
            raise HTTPException(status_code=400, detail="Invalid campaign_type")
        risk_scope = str(req.get("risk_scope", "P0+P1")).strip()
        if risk_scope not in {"P0-only", "P0+P1", "full"}:
            raise HTTPException(status_code=400, detail="Invalid risk_scope")
        story_keys = [str(k).strip() for k in (req.get("story_keys") or []) if str(k).strip()]
        if not story_keys:
            raise HTTPException(status_code=400, detail="At least one story_key is required")
        env_name = str(req.get("env_name", "local-sandbox")).strip() or "local-sandbox"
        campaign_owner = str(req.get("campaign_owner") or req.get("owner") or "qa-lead").strip() or "qa-lead"
        sprint_id = str(req.get("sprint_id")).strip() if req.get("sprint_id") else None
        sprint_name = str(req.get("sprint_name")).strip() if req.get("sprint_name") else None
        with Session(engine) as session:
            row = CampaignDefinition(
                name=name,
                campaign_type=ctype,
                story_keys_json=json.dumps(story_keys),
                risk_scope=risk_scope,
                env_name=env_name,
                sprint_id=sprint_id,
                sprint_name=sprint_name,
                campaign_owner=campaign_owner,
                owner=campaign_owner,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return serialize_campaign_definition(row)

    @api.get("/api/campaigns")
    def list_campaigns() -> list[dict]:
        from sqlmodel import Session, select

        with Session(engine) as session:
            defs = session.exec(select(CampaignDefinition).order_by(CampaignDefinition.created_at.desc())).all()  # type: ignore[arg-type]
            out: list[dict] = []
            for d in defs:
                latest = session.exec(
                    select(CampaignRun)
                    .where(CampaignRun.campaign_id == d.id)
                    .order_by(CampaignRun.created_at.desc())  # type: ignore[arg-type]
                ).first()
                out.append(serialize_campaign_definition(d, latest))
            return out

    @api.get("/api/sprints")
    async def list_sprints() -> dict:
        sprints = await jira.list_sprints()
        issues = await jira.list_issues()
        enriched: list[dict[str, Any]] = []
        for sp in sprints:
            sid = sp["id"]
            matching = [i for i in issues if i.get("sprint_id") == sid]
            enriched.append(
                {
                    **sp,
                    "story_count": len(matching),
                    "story_keys": [i["key"] for i in matching],
                }
            )
        unknown_keys = [i["key"] for i in issues if i.get("sprint_state") == "unknown"]
        backlog_keys = [i["key"] for i in issues if i.get("sprint_state") == "backlog"]
        return {
            "sprints": enriched,
            "backlog_story_keys": backlog_keys,
            "unmapped_story_keys": unknown_keys,
            "integration_note": (
                f"{len(unknown_keys)} issue(s) have unmapped/unknown sprint metadata."
                if unknown_keys
                else None
            ),
        }

    @api.get("/api/sprints/{sprint_id}/readiness")
    async def get_sprint_readiness(sprint_id: str) -> dict:
        result = await compute_sprint_readiness(engine, jira, sprint_id)
        if result is None:
            raise HTTPException(status_code=404, detail=f"Sprint '{sprint_id}' not found")
        return result

    @api.patch("/api/campaigns/{campaign_id}", dependencies=[Depends(require_permission("run_pipeline"))])
    def patch_campaign(campaign_id: str, req: dict) -> dict:
        from sqlmodel import Session

        with Session(engine) as session:
            camp = session.get(CampaignDefinition, campaign_id)
            if camp is None:
                raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found")
            updates: dict[str, object] = {}
            if "name" in req and str(req["name"]).strip():
                updates["name"] = str(req["name"]).strip()
            if "risk_scope" in req:
                rs = str(req["risk_scope"]).strip()
                if rs not in {"P0-only", "P0+P1", "full"}:
                    raise HTTPException(status_code=400, detail="Invalid risk_scope")
                updates["risk_scope"] = rs
            if "story_keys" in req:
                keys = [str(k).strip() for k in (req["story_keys"] or []) if str(k).strip()]
                if not keys:
                    raise HTTPException(status_code=400, detail="At least one story_key is required")
                updates["story_keys_json"] = json.dumps(keys)
            if "campaign_owner" in req and str(req["campaign_owner"]).strip():
                co = str(req["campaign_owner"]).strip()
                updates["campaign_owner"] = co
                updates["owner"] = co
            expected_ver = _parse_expected_version(req.get("expected_version"))
            if expected_ver is not None:
                new_ver = update_with_occ(session, "campaign_definitions", camp.id, expected_ver, updates)
                session.refresh(camp)
            else:
                for col, val in updates.items():
                    setattr(camp, col, val)
                camp.version += 1
                session.add(camp)
                session.commit()
                session.refresh(camp)
                new_ver = camp.version
            out = serialize_campaign_definition(camp)
            out["current_version"] = new_ver
            return out

    @api.post("/api/environments/discover", dependencies=[Depends(require_permission("run_pipeline"))])
    def discover_environment(req: dict) -> dict:
        target_url = str(req.get("target_url", "")).strip()
        if not target_url:
            raise HTTPException(status_code=400, detail="target_url is required")
        try:
            validate_target_url(target_url)
        except TargetNotAllowedError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        use_fallback = sandbox_app if target_url.rstrip("/") == "http://localhost:8100" else None
        return discover_target_profile(target_url, fallback_app=use_fallback, timeout_s=float(req.get("timeout_s", 2.0)))

    @api.get("/api/learning/candidates", dependencies=[Depends(require_permission("read"))])
    def get_learning_candidates(include_promoted: bool = True) -> list[dict]:
        return list_learning_candidates(engine, include_promoted=include_promoted)

    @api.post("/api/optimizer/propose", dependencies=[Depends(require_permission("manage_admin"))])
    async def optimizer_propose_endpoint(req: dict | None = None) -> dict:
        body = req or {}
        try:
            return await propose_skill_update(
                engine,
                repo_root=base,
                actor_id=str(body.get("actor_id", "admin")).strip() or "admin",
                min_candidates=int(body.get("min_candidates", 1)),
                target_rel_path=str(body.get("target_rel_path", "KNOWLEDGE_MAP.md")),
                proposed_addition=body.get("proposed_addition"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/api/optimizer/proposals", dependencies=[Depends(require_permission("read"))])
    def optimizer_list_proposals() -> list[dict]:
        return list_optimizer_proposals(engine)

    @api.post("/api/optimizer/proposals/{proposal_id}/decide", dependencies=[Depends(require_permission("manage_admin"))])
    def optimizer_decide_endpoint(proposal_id: str, req: dict) -> dict:
        decision = str(req.get("decision", "")).strip().lower()
        actor = str(req.get("actor_id", "admin")).strip() or "admin"
        reason = req.get("reason")
        try:
            out = decide_optimizer_proposal(
                engine,
                proposal_id,
                decision=decision,
                actor_id=actor,
                reason=str(reason) if reason is not None else None,
                repo_root=base,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if out is None:
            raise HTTPException(status_code=404, detail=f"Optimizer proposal '{proposal_id}' not found")
        return out

    @api.post("/api/learning/candidates/{candidate_id}/promote", dependencies=[Depends(require_permission("manage_admin"))])
    def promote_candidate_endpoint(candidate_id: str, req: dict | None = None) -> dict:
        actor = str((req or {}).get("actor_id", "admin")).strip() or "admin"
        promoted = promote_learning_candidate(
            engine,
            candidate_id,
            actor_id=actor,
            knowledge_map_path=base / "KNOWLEDGE_MAP.md",
        )
        if promoted is None:
            raise HTTPException(status_code=404, detail=f"Learning candidate '{candidate_id}' not found")
        return promoted

    @api.post("/api/campaigns/{campaign_id}/run", dependencies=[Depends(require_permission("run_pipeline"))])
    async def trigger_campaign_run(campaign_id: str, req: dict | None = None) -> dict:
        from sqlmodel import Session

        with Session(engine) as session:
            camp = session.get(CampaignDefinition, campaign_id)
            if camp is None:
                raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found")
        env = get_environment(engine, camp.env_name)
        if env is None:
            raise HTTPException(status_code=404, detail=f"Environment '{camp.env_name}' not found")
        target_url = env.base_url
        resolved_is_prod = bool(env.is_prod)
        try:
            validate_mutation_target(target_url, is_prod=resolved_is_prod)
        except TargetNotAllowedError as exc:
            raise HTTPException(status_code=403 if resolved_is_prod else 400, detail=str(exc)) from exc
        body = req or {}
        preflight = await run_preflight_canary(
            target_url=target_url,
            env_name=env.name,
            health_path=env.health_path or "/health",
            auth_persona=env.auth_persona,
            fallback_app=sandbox_app,
        )
        openapi_gate = await run_openapi_breaking_gate(
            engine,
            env_name=env.name,
            target_url=target_url,
            fallback_app=sandbox_app,
        )

        def _save_blocked_or_shadow_run(summary: dict[str, Any], verdict: str = "no-go") -> dict:
            row = CampaignRun(
                id=f"camp-{uuid4().hex[:8]}",
                campaign_id=camp.id,
                source=str(body.get("source", "ui_manual")),
                idempotency_key=str(body.get("idempotency_key") or f"campaign:{camp.id}:{uuid4().hex[:8]}"),
                status="completed",
                verdict=verdict,
                summary_json=json.dumps(summary),
                artifacts_json=json.dumps([]),
            )
            with Session(engine) as session:
                session.add(row)
                session.commit()
                session.refresh(row)
            return serialize_campaign_run(row)

        if preflight["status"] != "ok":
            return _save_blocked_or_shadow_run(
                {
                    "gate_status": "ENV_BLOCKED",
                    "reason": preflight["reason"],
                    "preflight": preflight,
                    "total_tests": 0,
                    "passed_tests": 0,
                    "failed_tests": 0,
                    "flaky_tests": 0,
                    "pass_rate_pct": 0.0,
                }
            )
        if openapi_gate["status"] == "blocked":
            return _save_blocked_or_shadow_run(
                {
                    "gate_status": "ENV_BLOCKED",
                    "reason": openapi_gate["reason"],
                    "openapi_gate": openapi_gate,
                    "total_tests": 0,
                    "passed_tests": 0,
                    "failed_tests": 0,
                    "flaky_tests": 0,
                    "pass_rate_pct": 0.0,
                }
            )

        mode = str(body.get("mode", "execute")).strip().lower()
        if mode == "shadow":
            shadow_requests = body.get("shadow_requests")
            if shadow_requests is None:
                shadow_requests = []
            if not isinstance(shadow_requests, list):
                raise HTTPException(status_code=400, detail="shadow_requests must be a list when mode='shadow'.")
            for idx, item in enumerate(shadow_requests):
                if not isinstance(item, dict):
                    raise HTTPException(status_code=400, detail=f"shadow_requests[{idx}] must be an object.")
                for numeric_key in ("expected_status", "observed_status"):
                    if numeric_key in item and item[numeric_key] is not None:
                        try:
                            int(item[numeric_key])
                        except (TypeError, ValueError) as exc:
                            raise HTTPException(
                                status_code=400,
                                detail=f"shadow_requests[{idx}].{numeric_key} must be an integer.",
                            ) from exc
                if "dom_diff_pct" in item and item["dom_diff_pct"] is not None:
                    try:
                        float(item["dom_diff_pct"])
                    except (TypeError, ValueError) as exc:
                        raise HTTPException(
                            status_code=400,
                            detail=f"shadow_requests[{idx}].dom_diff_pct must be numeric.",
                        ) from exc
            validated_shadow_requests = [item for item in shadow_requests if isinstance(item, dict)]
            shadow = classify_shadow_replay(validated_shadow_requests)
            failed_requests = len({int(diff.get("index", -1)) for diff in shadow["diffs"] if int(diff.get("index", -1)) >= 0})
            return _save_blocked_or_shadow_run(
                {
                    "gate_status": shadow["classification"],
                    "shadow": shadow,
                    "preflight": preflight,
                    "openapi_gate": openapi_gate,
                    "total_tests": len(validated_shadow_requests),
                    "passed_tests": len(validated_shadow_requests) - failed_requests,
                    "failed_tests": failed_requests,
                    "flaky_tests": 0,
                    "pass_rate_pct": round(((len(validated_shadow_requests) - failed_requests) / len(validated_shadow_requests)) * 100.0, 1)
                    if validated_shadow_requests
                    else 100.0,
                },
                verdict="conditional" if shadow["diff_count"] else "go",
            )

        lease_owner = f"camp-run:{campaign_id}:{uuid4().hex[:6]}"
        lease_key = f"env:{env.name}"
        lease = checkout_tdm_lease(engine, lease_key, lease_owner, ttl_seconds=900)
        if not lease["acquired"]:
            return _save_blocked_or_shadow_run(
                {
                    "gate_status": "ENV_BLOCKED",
                    "reason": f"TDM lease busy for {lease_key}",
                    "tdm_lease": lease,
                    "total_tests": 0,
                    "passed_tests": 0,
                    "failed_tests": 0,
                    "flaky_tests": 0,
                    "pass_rate_pct": 0.0,
                }
            )
        try:
            run = await run_campaign(
                engine=engine,
                jira=jira,
                tm=tm,
                target_app=sandbox_app,
                campaign=camp,
                target_url=target_url,
                artifact_root=base / "artifacts",
                source=str(body.get("source", "ui_manual")),
                idempotency_key=body.get("idempotency_key"),
            )
            return run
        finally:
            release_tdm_lease(engine, lease_key, lease_owner, cleanup_status="cleaned")

    @api.get("/api/tdm/leases", dependencies=[Depends(require_permission("read"))])
    def get_tdm_leases() -> dict:
        return {"leases": list_tdm_leases(engine)}

    @api.post("/api/tdm/leases/{resource_key}/release", dependencies=[Depends(require_permission("manage_admin"))])
    def force_release_tdm_lease(resource_key: str, req: dict | None = None) -> dict:
        body = req or {}
        owner = str(body.get("owner_run_id", "manual-release")).strip() or "manual-release"
        cleanup_status = str(body.get("cleanup_status", "cleaned")).strip() or "cleaned"
        return release_tdm_lease(engine, resource_key, owner, cleanup_status=cleanup_status, force=True)

    @api.get("/api/campaigns/{campaign_id}/runs")
    def list_campaign_runs(campaign_id: str) -> list[dict]:
        from sqlmodel import Session, select

        with Session(engine) as session:
            if session.get(CampaignDefinition, campaign_id) is None:
                raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found")
            runs = session.exec(
                select(CampaignRun)
                .where(CampaignRun.campaign_id == campaign_id)
                .order_by(CampaignRun.created_at.desc())  # type: ignore[arg-type]
            ).all()
            return [serialize_campaign_run(r) for r in runs]

    @api.get("/api/campaigns/{campaign_id}/export")
    async def export_campaign(campaign_id: str) -> dict:
        from sqlmodel import Session

        with Session(engine) as session:
            camp = session.get(CampaignDefinition, campaign_id)
            if camp is None:
                raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found")
        env = get_environment(engine, camp.env_name)
        if env is None:
            raise HTTPException(status_code=404, detail=f"Environment '{camp.env_name}' not found")
        return await export_campaign_package(jira, tm, camp, env.base_url, target_app=sandbox_app)

    def _validate_campaign_results(raw: Any) -> list[dict]:
        if not isinstance(raw, list) or not raw:
            raise HTTPException(status_code=400, detail="results must be a non-empty list of objects")
        validated: list[dict] = []
        for idx, item in enumerate(raw):
            if not isinstance(item, dict):
                raise HTTPException(status_code=400, detail=f"results[{idx}] must be an object")
            if not (item.get("ac_id") or item.get("test_id")) or not isinstance(item.get("status"), str) or not item["status"].strip():
                raise HTTPException(status_code=400, detail=f"results[{idx}] requires ac_id/test_id and status")
            validated.append(item)
        return validated

    @api.post("/api/campaigns/{campaign_id}/import-results", dependencies=[Depends(require_permission("run_pipeline"))])
    async def import_campaign_results_endpoint(campaign_id: str, req: dict) -> dict:
        from sqlmodel import Session

        with Session(engine) as session:
            camp = session.get(CampaignDefinition, campaign_id)
            if camp is None:
                raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found")
        results = _validate_campaign_results(req.get("results"))
        tm_provider = str(req.get("tm_provider", "testrail")).strip().lower()
        if tm_provider not in {"testrail", "xray", "reportportal"}:
            raise HTTPException(status_code=400, detail=f"Unsupported tm_provider '{tm_provider}'")
        idem = str(
            req.get("idempotency_key")
            or build_idempotency_key(
                "campaign",
                "import_results",
                campaign_id,
                {"tm_provider": tm_provider, "results": results},
            )
        )
        return await ingest_campaign_results(
            engine=engine,
            tm=tm,
            campaign=camp,
            results=results,
            source="external_import",
            idempotency_key=idem,
            artifacts=req.get("artifacts"),
            tm_provider=tm_provider,
            ext_connectors=ext_connectors,
        )

    @api.post("/api/campaigns/{campaign_id}/ci-callback", dependencies=[Depends(require_permission("run_pipeline"))])
    async def campaign_ci_callback(campaign_id: str, req: dict) -> dict:
        from sqlmodel import Session

        with Session(engine) as session:
            camp = session.get(CampaignDefinition, campaign_id)
            if camp is None:
                raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found")
        idem = str(req.get("idempotency_key", "")).strip()
        if not idem:
            raise HTTPException(status_code=400, detail="idempotency_key is required for CI callback")
        results = _validate_campaign_results(req.get("results"))
        tm_provider = str(req.get("tm_provider", "testrail")).strip().lower()
        if tm_provider not in {"testrail", "xray", "reportportal"}:
            raise HTTPException(status_code=400, detail=f"Unsupported tm_provider '{tm_provider}'")
        return await ingest_campaign_results(
            engine=engine,
            tm=tm,
            campaign=camp,
            results=results,
            source="ci_scheduled",
            idempotency_key=idem,
            artifacts=req.get("artifacts"),
            tm_provider=tm_provider,
            ext_connectors=ext_connectors,
        )

    @api.post("/api/campaigns/{campaign_id}/runs/{run_id}/override", dependencies=[Depends(require_permission("sign_waiver"))])
    def override_campaign_run_verdict(campaign_id: str, run_id: str, req: dict) -> dict:
        from sqlmodel import Session

        verdict = str(req.get("verdict", "")).strip().lower()
        reason = str(req.get("reason", "")).strip()
        actor = str(req.get("actor_id", "release-lead")).strip() or "release-lead"
        if verdict not in {"go", "conditional", "no-go"}:
            raise HTTPException(status_code=400, detail="verdict must be go, conditional, or no-go")
        if not reason:
            raise HTTPException(status_code=400, detail="Override reason is required")
        with Session(engine) as session:
            run = session.get(CampaignRun, run_id)
            if run is None or run.campaign_id != campaign_id:
                raise HTTPException(status_code=404, detail=f"CampaignRun '{run_id}' not found")
            run.verdict = verdict
            run.override_reason = reason
            run.override_actor = actor
            session.add(run)
            session.commit()
            session.refresh(run)
            return serialize_campaign_run(run)

    @api.post("/api/tdm/reset")
    async def reset_tdm(req: dict) -> dict:
        env_name = str(req.get("env_name", "")).strip() or "local-sandbox"
        env = get_environment(engine, env_name)
        if env is None:
            raise HTTPException(status_code=404, detail=f"Environment '{env_name}' not found")
        try:
            return await reset_tdm_target(env.base_url, env.name, fallback_app=sandbox_app)
        except TargetNotAllowedError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return api


app = create_api_app()
