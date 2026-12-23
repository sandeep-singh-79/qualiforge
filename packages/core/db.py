"""SQLite WAL engine, FTS5 setup, and Optimistic Concurrency Control helpers."""
from __future__ import annotations

from urllib.parse import quote_plus

from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine


class ConcurrencyConflictError(RuntimeError):
    """Raised when an Optimistic Concurrency Control update matches 0 rows."""


def sqlcipher_runtime_available() -> bool:
    try:
        import pysqlcipher3  # noqa: F401
    except ModuleNotFoundError:
        return False
    return True


def _resolve_engine_url(database_url: str, sqlcipher_profile: bool, sqlcipher_key: str | None) -> str:
    if not sqlcipher_profile:
        return database_url
    if not database_url.startswith("sqlite:///"):
        raise ValueError("SQLCipher profile currently supports only sqlite:/// URLs.")
    if not sqlcipher_key or not sqlcipher_key.strip():
        raise ValueError("SQLCipher profile enabled but SQLCIPHER_KEY is missing.")
    if not sqlcipher_runtime_available():
        raise RuntimeError("SQLCipher profile enabled but pysqlcipher3 is not installed.")
    db_path = database_url.removeprefix("sqlite:///")
    return f"sqlite+pysqlcipher://:{quote_plus(sqlcipher_key)}@/{db_path}"


def get_engine(
    database_url: str = "sqlite:///pipeline.db",
    *,
    sqlcipher_profile: bool = False,
    sqlcipher_key: str | None = None,
) -> Engine:
    engine_url = _resolve_engine_url(database_url, sqlcipher_profile, sqlcipher_key)
    connect_args = {"check_same_thread": False} if engine_url.startswith("sqlite") else {}
    engine = create_engine(engine_url, connect_args=connect_args)

    if engine_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            if sqlcipher_profile and sqlcipher_key:
                escaped_key = sqlcipher_key.replace("'", "''")
                cursor.execute(f"PRAGMA key='{escaped_key}';")
                cursor.execute("PRAGMA cipher_memory_security = ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

    return engine


def init_db(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts "
                    "USING fts5(entry_id UNINDEXED, service_scope, content);"
                )
            )
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(runs)")).fetchall()}
            if cols and "random_seed" not in cols:
                conn.execute(text("ALTER TABLE runs ADD COLUMN random_seed INTEGER DEFAULT 42;"))
            if cols and "env_name" not in cols:
                conn.execute(text("ALTER TABLE runs ADD COLUMN env_name TEXT DEFAULT 'local-sandbox';"))
            if cols and "feature_flags_json" not in cols:
                conn.execute(text("ALTER TABLE runs ADD COLUMN feature_flags_json TEXT DEFAULT '{}';"))
            nfr_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(nfr_reports)")).fetchall()}
            if nfr_cols and "source_run_id" not in nfr_cols:
                conn.execute(text("ALTER TABLE nfr_reports ADD COLUMN source_run_id TEXT;"))
            outbox_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(sync_outbox)")).fetchall()}
            if outbox_cols and "semantic_key" not in outbox_cols:
                conn.execute(text("ALTER TABLE sync_outbox ADD COLUMN semantic_key TEXT;"))
            if outbox_cols and "external_id" not in outbox_cols:
                conn.execute(text("ALTER TABLE sync_outbox ADD COLUMN external_id TEXT;"))
            if outbox_cols and "processing_started_at" not in outbox_cols:
                conn.execute(text("ALTER TABLE sync_outbox ADD COLUMN processing_started_at DATETIME;"))
            env_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(environments)")).fetchall()}
            if env_cols and "is_prod" not in env_cols:
                conn.execute(text("ALTER TABLE environments ADD COLUMN is_prod BOOLEAN DEFAULT 0;"))


def update_with_occ(
    session: Session,
    table_name: str,
    record_id: str,
    expected_version: int,
    updates: dict[str, object],
) -> int:
    """Update a Blackboard row only if version matches; increments version atomically."""
    if not updates:
        return expected_version
    set_clauses = ", ".join(f"{col} = :{col}" for col in updates)
    sql = text(
        f"UPDATE {table_name} SET {set_clauses}, version = version + 1 "
        "WHERE id = :record_id AND version = :expected_version"
    )
    params = {**updates, "record_id": record_id, "expected_version": expected_version}
    result = session.execute(sql, params)
    if result.rowcount == 0:
        raise ConcurrencyConflictError(
            f"OCC conflict on {table_name}({record_id}) expected version={expected_version}"
        )
    session.commit()
    return expected_version + 1
