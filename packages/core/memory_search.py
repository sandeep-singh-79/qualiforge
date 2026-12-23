"""MemorySearchProtocol boundary: SQLite FTS5 in v1/v1.5, pgvector in v2.3."""
from __future__ import annotations

from typing import Protocol
from sqlalchemy import text
from sqlalchemy.engine import Engine


class MemorySearchProtocol(Protocol):
    def index_entry(self, entry_id: str, service_scope: str, content: str) -> None: ...
    def search(self, query: str, limit: int = 5) -> list[str]: ...


class SqliteFtsMemorySearch:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def index_entry(self, entry_id: str, service_scope: str, content: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text("INSERT INTO memory_fts (entry_id, service_scope, content) VALUES (:id, :scope, :content)"),
                {"id": entry_id, "scope": service_scope, "content": content},
            )

    def search(self, query: str, limit: int = 5) -> list[str]:
        with self.engine.begin() as conn:
            rows = conn.execute(
                text("SELECT entry_id FROM memory_fts WHERE memory_fts MATCH :q LIMIT :lim"),
                {"q": query, "lim": limit},
            ).fetchall()
        return [r[0] for r in rows]
