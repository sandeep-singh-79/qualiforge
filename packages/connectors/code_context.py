"""CodeContextProtocol implementation: git diff slicing + optional Graphify MCP hook."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


class LocalCodeContext:
    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root
        self.graphify_dir = repo_root / "graphify-out"

    async def get_changed_slices(self, base_ref: str = "HEAD~1", head_ref: str = "HEAD") -> list[dict]:
        proc = subprocess.run(
            ["git", "-C", str(self.repo_root), "diff", "--unified=3", base_ref, head_ref],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return []
        slices: list[dict] = []
        current_file = ""
        buf: list[str] = []
        for line in proc.stdout.splitlines():
            if line.startswith("+++ b/"):
                if current_file and buf:
                    slices.append({"file": current_file, "diff": "\n".join(buf[:80])})
                current_file = line.removeprefix("+++ b/")
                buf = []
            elif current_file:
                buf.append(line)
        if current_file and buf:
            slices.append({"file": current_file, "diff": "\n".join(buf[:80])})
        return slices

    async def query_impacted_symbols(self, symbols: list[str]) -> list[str]:
        """Use Graphify graph.json if available, else return input symbols."""
        graph_file = self.graphify_dir / "graph.json"
        if not graph_file.exists():
            return symbols
        data = json.loads(graph_file.read_text(encoding="utf-8"))
        edges = data.get("links", [])
        impacted = set(symbols)
        for edge in edges:
            src = str(edge.get("source", ""))
            tgt = str(edge.get("target", ""))
            if src in impacted:
                impacted.add(tgt)
        return sorted(impacted)
