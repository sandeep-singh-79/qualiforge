"""Code graph cache + query utilities (Graphify-first with deterministic fallback)."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
from typing import Any

from sqlmodel import Session, select

from packages.core.models import CodeGraphEdge


GRAPHIFY_REFRESH_ENV = "GRAPHIFY_MCP_REFRESH_CMD"
GRAPHIFY_FILE_RELATIVE_PATH = Path("graphify-out/graph.json")


class CodeGraphQueryError(RuntimeError):
    """Raised when code-graph query inputs or graph content are invalid."""


class CodeGraphRefreshError(CodeGraphQueryError):
    """Raised when live Graphify refresh fails."""


@dataclass
class CodeGraphRefreshMeta:
    source: str
    edge_count: int
    graph_hash: str | None = None
    refresh_warning: str | None = None


def _hash_obj(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def _normalize_symbol(value: str) -> str:
    return value.strip().lower()


def _extract_symbol(value: object) -> str:
    if isinstance(value, str):
        return _normalize_symbol(value)
    if isinstance(value, dict):
        for key in ("id", "symbol", "name", "label"):
            raw = value.get(key)
            if isinstance(raw, str) and raw.strip():
                return _normalize_symbol(raw)
    return ""


def _extract_file(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        for key in ("file", "path", "filepath", "filePath"):
            raw = value.get(key)
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
    return None


def _node_file(value: object, nodes_by_id: dict[str, dict[str, Any]]) -> str | None:
    if isinstance(value, dict):
        return _extract_file(value)
    if isinstance(value, str):
        node = nodes_by_id.get(value)
        if node:
            return _extract_file(node)
    return None


def _parse_graphify_links(payload: dict[str, Any]) -> list[tuple[str, str, str, str | None, str | None]]:
    links = payload.get("links")
    if not isinstance(links, list):
        raise CodeGraphQueryError("Graphify graph payload is missing a valid 'links' array.")

    nodes_by_id: dict[str, dict[str, Any]] = {}
    nodes = payload.get("nodes")
    if isinstance(nodes, list):
        for node in nodes:
            if isinstance(node, dict):
                node_id = node.get("id")
                if isinstance(node_id, str) and node_id:
                    nodes_by_id[node_id] = node

    seen: set[tuple[str, str, str]] = set()
    parsed: list[tuple[str, str, str, str | None, str | None]] = []
    for link in links:
        if not isinstance(link, dict):
            continue
        src_raw = link.get("source")
        tgt_raw = link.get("target")
        src = _extract_symbol(src_raw)
        tgt = _extract_symbol(tgt_raw)
        if not src or not tgt:
            continue
        relation = str(link.get("relation") or link.get("type") or "calls").strip().lower() or "calls"
        dedup_key = (src, tgt, relation)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        src_file = (
            _extract_file(link.get("source_file"))
            or _extract_file(link.get("sourcePath"))
            or _node_file(src_raw, nodes_by_id)
        )
        tgt_file = (
            _extract_file(link.get("target_file"))
            or _extract_file(link.get("targetPath"))
            or _node_file(tgt_raw, nodes_by_id)
        )
        parsed.append((src, tgt, relation, src_file, tgt_file))
    return parsed


def _read_graphify_file(repo_root: Path) -> dict[str, Any] | None:
    graph_path = repo_root / GRAPHIFY_FILE_RELATIVE_PATH
    if not graph_path.exists():
        return None
    try:
        return json.loads(graph_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CodeGraphQueryError(f"Invalid JSON in {graph_path}: {exc}") from exc


def _parse_json_stdout(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            return None
        candidate = text[start : end + 1]
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None


def _run_graphify_refresh_command(repo_root: Path) -> dict[str, Any] | None:
    cmd = os.getenv(GRAPHIFY_REFRESH_ENV, "").strip()
    if not cmd:
        return None
    args = shlex.split(cmd)
    if not args:
        return None
    try:
        proc = subprocess.run(
            args,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=45,
        )
    except subprocess.TimeoutExpired as exc:
        raise CodeGraphRefreshError("Graphify MCP refresh command timed out after 45s.") from exc
    if proc.returncode != 0:
        stderr = (proc.stderr or proc.stdout or "").strip()
        detail = stderr[:240] if stderr else "no stderr output"
        raise CodeGraphRefreshError(
            f"Graphify MCP refresh command failed with exit {proc.returncode}: {detail}"
        )
    return _parse_json_stdout(proc.stdout)


def _load_cached_edges(engine: Any) -> list[CodeGraphEdge]:
    with Session(engine) as session:
        return session.exec(select(CodeGraphEdge).where(CodeGraphEdge.provider == "graphify")).all()


def refresh_code_graph_cache(
    engine: Any,
    repo_root: Path,
    *,
    prefer_live_mcp: bool = True,
) -> CodeGraphRefreshMeta:
    payload: dict[str, Any] | None = None
    source = "fallback"
    refresh_warning: str | None = None

    if prefer_live_mcp:
        try:
            payload = _run_graphify_refresh_command(repo_root)
            if payload is not None:
                source = "graphify_mcp"
        except CodeGraphRefreshError as exc:
            refresh_warning = str(exc)

    if payload is None:
        payload = _read_graphify_file(repo_root)
        if payload is not None:
            source = "graphify_file"

    if payload is None:
        cached = _load_cached_edges(engine)
        return CodeGraphRefreshMeta(
            source="cache" if cached else "fallback",
            edge_count=len(cached),
            refresh_warning=refresh_warning,
        )

    links = _parse_graphify_links(payload)
    graph_hash = _hash_obj(payload)

    with Session(engine) as session:
        existing = session.exec(select(CodeGraphEdge).where(CodeGraphEdge.provider == "graphify")).all()
        for row in existing:
            session.delete(row)
        for src, tgt, relation, src_file, tgt_file in links:
            session.add(
                CodeGraphEdge(
                    source_symbol=src,
                    target_symbol=tgt,
                    relation=relation,
                    provider="graphify",
                    source_file=src_file,
                    target_file=tgt_file,
                    graph_hash=graph_hash,
                )
            )
        session.commit()

    return CodeGraphRefreshMeta(
        source=source,
        edge_count=len(links),
        graph_hash=graph_hash,
        refresh_warning=refresh_warning,
    )


def query_code_graph(
    engine: Any,
    repo_root: Path,
    *,
    symbols: list[str],
    max_depth: int = 2,
    refresh: bool = False,
    prefer_live_mcp: bool = True,
) -> dict[str, Any]:
    if max_depth < 1 or max_depth > 6:
        raise ValueError("max_depth must be between 1 and 6.")

    seeds: list[str] = []
    seen: set[str] = set()
    for raw in symbols:
        sym = _normalize_symbol(raw)
        if not sym or sym in seen:
            continue
        seen.add(sym)
        seeds.append(sym)
    if not seeds:
        raise ValueError("At least one non-empty symbol is required.")

    refresh_meta: CodeGraphRefreshMeta | None = None
    cached_edges = _load_cached_edges(engine)
    if refresh:
        refresh_meta = refresh_code_graph_cache(
            engine,
            repo_root,
            prefer_live_mcp=prefer_live_mcp,
        )
        cached_edges = _load_cached_edges(engine)
    elif not cached_edges:
        refresh_meta = refresh_code_graph_cache(
            engine,
            repo_root,
            prefer_live_mcp=False,
        )
        cached_edges = _load_cached_edges(engine)

    adjacency: dict[str, set[tuple[str, str]]] = {}
    for edge in cached_edges:
        adjacency.setdefault(edge.source_symbol, set()).add((edge.target_symbol, edge.relation))

    seed_set = set(seeds)
    node_depth: dict[str, int] = {seed: 0 for seed in seeds}
    traversed: set[tuple[str, str, str]] = set()
    queue: deque[str] = deque(seeds)
    while queue:
        current = queue.popleft()
        depth = node_depth[current]
        if depth >= max_depth:
            continue
        for neighbor, relation in sorted(adjacency.get(current, set()), key=lambda item: (item[0], item[1])):
            traversed.add((current, neighbor, relation))
            next_depth = depth + 1
            known_depth = node_depth.get(neighbor)
            if known_depth is None or next_depth < known_depth:
                node_depth[neighbor] = next_depth
                queue.append(neighbor)

    nodes = [
        {"symbol": symbol, "depth": depth, "is_seed": symbol in seed_set}
        for symbol, depth in sorted(node_depth.items(), key=lambda item: (item[1], item[0]))
    ]
    edges = [
        {"source": src, "target": tgt, "relation": relation}
        for src, tgt, relation in sorted(traversed)
    ]

    if cached_edges:
        if refresh_meta and refresh_meta.source in {"graphify_mcp", "graphify_file"}:
            source = refresh_meta.source
        else:
            source = "cache"
    elif refresh_meta and refresh_meta.source in {"graphify_mcp", "graphify_file"}:
        source = refresh_meta.source
    else:
        source = "fallback"

    return {
        "source": source,
        "seeds": seeds,
        "max_depth": max_depth,
        "nodes": nodes,
        "edges": edges,
        "cache": {
            "total_edges": len(cached_edges),
            "traversed_edges": len(edges),
            "refreshed": refresh_meta is not None,
            "refresh_warning": refresh_meta.refresh_warning if refresh_meta else None,
        },
    }

