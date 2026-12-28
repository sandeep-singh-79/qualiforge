from __future__ import annotations

from pathlib import Path

from packages.core.contracts import AutonomousWriteGuard, PipelineRunRequest


def test_pipeline_run_request_contract_defaults() -> None:
    req = PipelineRunRequest()
    assert req.jira_key == "SHOP-101"
    assert req.mode == "hitl"
    assert req.autonomous_external_writes_enabled is False
    assert req.include_nfr is False


def test_autonomous_write_guard_contract_shape() -> None:
    guard = AutonomousWriteGuard(
        mode="autonomous",
        external_writes_enabled=True,
        external_writes_verified=True,
        external_writes_performed=True,
        reasons=[],
    )
    assert guard.mode == "autonomous"
    assert guard.external_writes_enabled is True
    assert guard.external_writes_verified is True
    assert guard.external_writes_performed is True


def test_typescript_pipeline_result_includes_guard_fields() -> None:
    types_path = Path(__file__).resolve().parents[1] / "apps" / "web" / "src" / "components" / "types.ts"
    content = types_path.read_text(encoding="utf-8")
    assert "autonomous_write_guard?" in content
    assert "external_writes_enabled: boolean;" in content
    assert "external_writes_verified: boolean;" in content
    assert "external_writes_performed: boolean;" in content


def test_generation_gap_contract_mirrored_in_types_ts() -> None:
    root = Path(__file__).resolve().parents[1]
    contracts = (root / "packages" / "core" / "contracts.py").read_text(encoding="utf-8")
    models = (root / "packages" / "core" / "models.py").read_text(encoding="utf-8")
    types_ts = (root / "apps" / "web" / "src" / "components" / "types.ts").read_text(encoding="utf-8")
    assert "class GenerationGap(BaseModel):" in contracts
    assert "class GenerationGapRow(SQLModel, table=True):" in models
    assert "export type GenerationGap = {" in types_ts
    assert 'priority: "P0" | "P1" | "P2";' in types_ts
    assert "generation_gaps?: GenerationGap[];" in types_ts
    assert 'generation_status?: "completed" | "needs_po_clarification";' in types_ts
