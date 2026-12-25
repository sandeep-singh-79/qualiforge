"""Tests for backlog #62: code graph cache/query, API endpoint, and impact expansion."""
from __future__ import annotations

import json
from pathlib import Path
from shlex import quote
import sys

from fastapi.testclient import TestClient

from apps.api.main import create_api_app
from packages.agents.graph import expand_impacted_symbols, is_proposal_impacted
from packages.core.code_graph import query_code_graph
from packages.core.db import get_engine, init_db


def _write_graph(repo_root: Path, links: list[dict[str, str]]) -> None:
    graph_dir = repo_root / "graphify-out"
    graph_dir.mkdir(parents=True, exist_ok=True)
    (graph_dir / "graph.json").write_text(json.dumps({"links": links}), encoding="utf-8")


def test_query_code_graph_refresh_from_file_and_cache(tmp_path: Path) -> None:
    _write_graph(
        tmp_path,
        [
            {"source": "apply_coupon", "target": "compute_cart", "type": "calls"},
            {"source": "compute_cart", "target": "checkout_total", "type": "calls"},
        ],
    )
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    init_db(engine)

    fresh = query_code_graph(
        engine,
        tmp_path,
        symbols=["apply_coupon"],
        max_depth=2,
        refresh=True,
        prefer_live_mcp=False,
    )
    assert fresh["source"] == "graphify_file"
    assert [n["symbol"] for n in fresh["nodes"]] == ["apply_coupon", "compute_cart", "checkout_total"]
    assert [n["depth"] for n in fresh["nodes"]] == [0, 1, 2]
    assert fresh["cache"]["total_edges"] == 2
    assert fresh["cache"]["refreshed"] is True

    cached = query_code_graph(
        engine,
        tmp_path,
        symbols=["apply_coupon"],
        max_depth=2,
        refresh=False,
        prefer_live_mcp=False,
    )
    assert cached["source"] == "cache"
    assert [n["symbol"] for n in cached["nodes"]] == ["apply_coupon", "compute_cart", "checkout_total"]
    assert cached["cache"]["total_edges"] == 2
    assert cached["cache"]["refreshed"] is False


def test_query_code_graph_preserves_relation_cardinality(tmp_path: Path) -> None:
    _write_graph(
        tmp_path,
        [
            {"source": "checkout", "target": "compute_tax", "type": "calls"},
            {"source": "checkout", "target": "compute_tax", "type": "imports"},
        ],
    )
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    init_db(engine)

    out = query_code_graph(
        engine,
        tmp_path,
        symbols=["checkout"],
        max_depth=1,
        refresh=True,
        prefer_live_mcp=False,
    )
    assert out["source"] == "graphify_file"
    relations = {(edge["source"], edge["target"], edge["relation"]) for edge in out["edges"]}
    assert ("checkout", "compute_tax", "calls") in relations
    assert ("checkout", "compute_tax", "imports") in relations
    assert out["cache"]["traversed_edges"] == 2


def test_query_code_graph_refresh_from_live_mcp_command(monkeypatch, tmp_path: Path) -> None:
    script = tmp_path / "emit_graph.py"
    script.write_text(
        (
            "import json\n"
            "print(json.dumps({'links': [{'source': 'create_booking', 'target': 'booking_api'}]}))\n"
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(
        "GRAPHIFY_MCP_REFRESH_CMD",
        f"{quote(sys.executable)} {quote(str(script))}",
    )

    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    init_db(engine)
    out = query_code_graph(
        engine,
        tmp_path,
        symbols=["create_booking"],
        max_depth=1,
        refresh=True,
        prefer_live_mcp=True,
    )
    assert out["source"] == "graphify_mcp"
    assert [n["symbol"] for n in out["nodes"]] == ["create_booking", "booking_api"]


def test_code_graph_query_endpoint(tmp_path: Path) -> None:
    _write_graph(
        tmp_path,
        [
            {"source": "apply_coupon", "target": "compute_cart"},
            {"source": "compute_cart", "target": "checkout_total"},
        ],
    )
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    ok = client.post(
        "/api/code-graph/query",
        json={
            "symbols": ["apply_coupon"],
            "max_depth": 2,
            "refresh": True,
            "prefer_live_mcp": False,
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["source"] == "graphify_file"
    assert [n["symbol"] for n in body["nodes"]] == ["apply_coupon", "compute_cart", "checkout_total"]

    bad = client.post("/api/code-graph/query", json={"symbols": [], "max_depth": 2})
    assert bad.status_code == 400
    assert "At least one symbol is required." in bad.json()["detail"]

    too_many = client.post(
        "/api/code-graph/query",
        json={"symbols": [f"s{i}" for i in range(65)], "max_depth": 2},
    )
    assert too_many.status_code == 413
    assert "Max allowed is 64" in too_many.json()["detail"]

    too_long = client.post(
        "/api/code-graph/query",
        json={"symbols": ["a" * 161], "max_depth": 2},
    )
    assert too_long.status_code == 413
    assert "Symbol length exceeds 160" in too_long.json()["detail"]

    invalid_depth = client.post(
        "/api/code-graph/query",
        json={"symbols": ["apply_coupon"], "max_depth": 0},
    )
    assert invalid_depth.status_code == 422


def test_query_code_graph_validation_and_mcp_failure_fallback(monkeypatch, tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    init_db(engine)

    script = tmp_path / "fail_graph.py"
    script.write_text(
        (
            "import sys\n"
            "print('graph refresh failed', file=sys.stderr)\n"
            "raise SystemExit(2)\n"
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(
        "GRAPHIFY_MCP_REFRESH_CMD",
        f"{quote(sys.executable)} {quote(str(script))}",
    )

    out = query_code_graph(
        engine,
        tmp_path,
        symbols=["apply_coupon"],
        max_depth=2,
        refresh=True,
        prefer_live_mcp=True,
    )
    assert out["source"] == "fallback"
    assert out["nodes"] == [{"symbol": "apply_coupon", "depth": 0, "is_seed": True}]
    assert out["cache"]["total_edges"] == 0
    assert "failed with exit" in (out["cache"]["refresh_warning"] or "")

    import pytest

    with pytest.raises(ValueError, match="between 1 and 6"):
        query_code_graph(engine, tmp_path, symbols=["x"], max_depth=0)
    with pytest.raises(ValueError, match="At least one non-empty symbol"):
        query_code_graph(engine, tmp_path, symbols=["", " "], max_depth=1)


def test_query_code_graph_does_not_invoke_live_mcp_when_refresh_off(monkeypatch, tmp_path: Path) -> None:
    engine = get_engine(f"sqlite:///{tmp_path / 'pipeline.db'}")
    init_db(engine)

    script = tmp_path / "fail_if_called.py"
    script.write_text(
        (
            "import sys\n"
            "print('should-not-run', file=sys.stderr)\n"
            "raise SystemExit(2)\n"
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(
        "GRAPHIFY_MCP_REFRESH_CMD",
        f"{quote(sys.executable)} {quote(str(script))}",
    )

    out = query_code_graph(
        engine,
        tmp_path,
        symbols=["apply_coupon"],
        max_depth=1,
        refresh=False,
        prefer_live_mcp=True,
    )
    assert out["source"] == "fallback"
    assert out["cache"]["refresh_warning"] is None


def test_code_graph_query_endpoint_returns_500_on_invalid_graph_file(tmp_path: Path) -> None:
    graph_dir = tmp_path / "graphify-out"
    graph_dir.mkdir(parents=True, exist_ok=True)
    (graph_dir / "graph.json").write_text("{invalid-json", encoding="utf-8")

    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)
    bad_graph = client.post(
        "/api/code-graph/query",
        json={
            "symbols": ["apply_coupon"],
            "max_depth": 2,
            "refresh": True,
            "prefer_live_mcp": False,
        },
    )
    assert bad_graph.status_code == 500
    assert "Invalid JSON" in bad_graph.json()["detail"]


def test_is_proposal_impacted_uses_code_graph_expansion(tmp_path: Path) -> None:
    from packages.core.contracts import TestProposal

    _write_graph(tmp_path, [{"source": "create_booking", "target": "booking_api"}])
    changed_py = tmp_path / "bookings_api.py"
    changed_py.write_text("def create_booking():\n    return '/api/bookings'\n", encoding="utf-8")

    impacted = TestProposal(
        ac_id="AC-1",
        title="Booking API regression",
        test_type="api",
        technique="boundary",
        priority="P1",
        target_file_path="tests/generated/test_booking.py",
        code_diff="def test_booking(client): client.post('/api/booking_api')",
        rationale="booking path",
    )
    unrelated = TestProposal(
        ac_id="AC-2",
        title="Catalog API regression",
        test_type="api",
        technique="boundary",
        priority="P1",
        target_file_path="tests/generated/test_catalog.py",
        code_diff="def test_catalog(client): client.get('/api/catalog')",
        rationale="catalog path",
    )

    changed = [str(changed_py)]
    assert is_proposal_impacted(impacted, changed, repo_root=tmp_path) is True
    assert is_proposal_impacted(unrelated, changed, repo_root=tmp_path) is False


def test_expand_impacted_symbols_refreshes_updated_graph_file(tmp_path: Path) -> None:
    _write_graph(tmp_path, [{"source": "create_booking", "target": "booking_api"}])
    changed_py = tmp_path / "bookings_api.py"
    changed_py.write_text("def create_booking():\n    return '/api/bookings'\n", encoding="utf-8")

    changed = [str(changed_py)]
    first = expand_impacted_symbols(changed, repo_root=tmp_path, max_depth=1)
    assert "booking_api" in first

    _write_graph(tmp_path, [{"source": "create_booking", "target": "booking_service"}])
    second = expand_impacted_symbols(changed, repo_root=tmp_path, max_depth=1)
    assert "booking_service" in second
    assert "booking_api" not in second

