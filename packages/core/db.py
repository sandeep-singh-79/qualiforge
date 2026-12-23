"""SQLite WAL engine, FTS5 setup, and Optimistic Concurrency Control helpers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine, select


class ConcurrencyConflictError(RuntimeError):
    """Raised when an Optimistic Concurrency Control update matches 0 rows."""

    def __init__(
        self,
        message: str,
        *,
        entity: str = "",
        record_id: str = "",
        expected_version: int = 0,
        actual_version: int | None = None,
    ) -> None:
        super().__init__(message)
        self.entity = entity
        self.record_id = record_id
        self.expected_version = expected_version
        self.actual_version = actual_version

    def to_envelope(self) -> dict[str, object]:
        return {
            "code": "OCC_CONFLICT",
            "entity": self.entity,
            "id": self.record_id,
            "expected_version": self.expected_version,
            "actual_version": self.actual_version,
            "retryable": True,
            "detail": str(self),
        }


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
            req_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(requirements)")).fetchall()}
            if req_cols and "sprint_id" not in req_cols:
                conn.execute(text("ALTER TABLE requirements ADD COLUMN sprint_id TEXT;"))
            if req_cols and "sprint_name" not in req_cols:
                conn.execute(text("ALTER TABLE requirements ADD COLUMN sprint_name TEXT;"))
            if req_cols and "sprint_state" not in req_cols:
                conn.execute(text("ALTER TABLE requirements ADD COLUMN sprint_state TEXT;"))
            if req_cols and "assignee" not in req_cols:
                conn.execute(text("ALTER TABLE requirements ADD COLUMN assignee TEXT DEFAULT 'Unassigned';"))
            camp_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(campaign_definitions)")).fetchall()}
            if camp_cols and "sprint_id" not in camp_cols:
                conn.execute(text("ALTER TABLE campaign_definitions ADD COLUMN sprint_id TEXT;"))
            if camp_cols and "sprint_name" not in camp_cols:
                conn.execute(text("ALTER TABLE campaign_definitions ADD COLUMN sprint_name TEXT;"))
            if camp_cols and "campaign_owner" not in camp_cols:
                conn.execute(text("ALTER TABLE campaign_definitions ADD COLUMN campaign_owner TEXT DEFAULT 'qa-lead';"))
                conn.execute(
                    text("UPDATE campaign_definitions SET campaign_owner = owner WHERE owner IS NOT NULL AND owner != '';")
                )
            if camp_cols and "version" not in camp_cols:
                conn.execute(text("ALTER TABLE campaign_definitions ADD COLUMN version INTEGER DEFAULT 1;"))
            if camp_cols and "lease_owner" not in camp_cols:
                conn.execute(text("ALTER TABLE campaign_definitions ADD COLUMN lease_owner TEXT;"))
            if camp_cols and "lease_expires_at" not in camp_cols:
                conn.execute(text("ALTER TABLE campaign_definitions ADD COLUMN lease_expires_at DATETIME;"))
            mem_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(memory_entries)")).fetchall()}
            if mem_cols and "promoted" not in mem_cols:
                conn.execute(text("ALTER TABLE memory_entries ADD COLUMN promoted BOOLEAN DEFAULT 0;"))
            if mem_cols and "promoted_at" not in mem_cols:
                conn.execute(text("ALTER TABLE memory_entries ADD COLUMN promoted_at DATETIME;"))
            if mem_cols and "promoted_by" not in mem_cols:
                conn.execute(text("ALTER TABLE memory_entries ADD COLUMN promoted_by TEXT;"))
            if mem_cols and "provenance_json" not in mem_cols:
                conn.execute(text("ALTER TABLE memory_entries ADD COLUMN provenance_json TEXT DEFAULT '{}';"))


def _record_concurrency_event(session: Session, event_type: str, entity: str, record_id: str, detail: str = "") -> None:
    from packages.core.models import ConcurrencyEventRow

    session.add(
        ConcurrencyEventRow(
            event_type=event_type,
            entity=entity,
            record_id=record_id,
            detail=detail,
        )
    )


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
        row = session.execute(
            text(f"SELECT version FROM {table_name} WHERE id = :record_id"),
            {"record_id": record_id},
        ).first()
        actual_ver = int(row[0]) if row else None
        _record_concurrency_event(
            session,
            "occ_conflict",
            table_name,
            record_id,
            f"expected={expected_version}, actual={actual_ver}",
        )
        session.commit()
        raise ConcurrencyConflictError(
            f"OCC conflict on {table_name}({record_id}) expected version={expected_version}, actual={actual_ver}",
            entity=table_name,
            record_id=record_id,
            expected_version=expected_version,
            actual_version=actual_ver,
        )
    session.commit()
    return expected_version + 1


def acquire_lease(
    engine: Engine,
    table_name: str,
    record_id: str,
    owner: str,
    ttl_seconds: int = 60,
) -> bool:
    """Atomically acquire or reclaim an expired lease on a Blackboard row."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=max(1, ttl_seconds))
    with Session(engine) as session:
        cur = session.execute(
            text(f"SELECT lease_owner, lease_expires_at FROM {table_name} WHERE id = :record_id"),
            {"record_id": record_id},
        ).first()
        was_expired = False
        if cur and cur[0] and cur[0] != owner and cur[1] is not None:
            exp_val = cur[1]
            if isinstance(exp_val, str):
                try:
                    exp_dt = datetime.fromisoformat(exp_val.replace("Z", "+00:00"))
                except ValueError:
                    exp_dt = now
            else:
                exp_dt = exp_val
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            if exp_dt <= now:
                was_expired = True

        res = session.execute(
            text(
                f"UPDATE {table_name} SET lease_owner = :owner, lease_expires_at = :expires_at "
                "WHERE id = :record_id AND (lease_owner IS NULL OR lease_owner = :owner OR lease_expires_at <= :now)"
            ),
            {"owner": owner, "expires_at": expires_at, "record_id": record_id, "now": now},
        )
        if res.rowcount == 1:
            if was_expired:
                _record_concurrency_event(
                    session,
                    "lease_reclaimed",
                    table_name,
                    record_id,
                    f"reclaimed_by={owner} from={cur[0]}",
                )
            session.commit()
            return True
        _record_concurrency_event(
            session,
            "lease_contention",
            table_name,
            record_id,
            f"contended_by={owner} held_by={cur[0] if cur else None}",
        )
        session.commit()
        return False


def renew_lease(
    engine: Engine,
    table_name: str,
    record_id: str,
    owner: str,
    ttl_seconds: int = 60,
) -> bool:
    """Heartbeat renewal for an active lease held by owner."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=max(1, ttl_seconds))
    with Session(engine) as session:
        res = session.execute(
            text(
                f"UPDATE {table_name} SET lease_expires_at = :expires_at "
                "WHERE id = :record_id AND lease_owner = :owner AND lease_expires_at > :now"
            ),
            {"expires_at": expires_at, "record_id": record_id, "owner": owner, "now": now},
        )
        session.commit()
        return res.rowcount == 1


def release_lease(engine: Engine, table_name: str, record_id: str, owner: str) -> bool:
    """Release a lease if still held by owner."""
    with Session(engine) as session:
        res = session.execute(
            text(
                f"UPDATE {table_name} SET lease_owner = NULL, lease_expires_at = NULL "
                "WHERE id = :record_id AND lease_owner = :owner"
            ),
            {"record_id": record_id, "owner": owner},
        )
        session.commit()
        return res.rowcount == 1


def get_concurrency_metrics(engine: Engine) -> dict[str, int]:
    """Return OCC conflict and lease contention/reclaim counts for dashboard observability."""
    from packages.core.models import ConcurrencyEventRow

    with Session(engine) as session:
        rows = session.exec(select(ConcurrencyEventRow)).all()
    return {
        "occ_conflicts": sum(1 for r in rows if r.event_type == "occ_conflict"),
        "leases_reclaimed": sum(1 for r in rows if r.event_type == "lease_reclaimed"),
        "lease_contentions": sum(1 for r in rows if r.event_type == "lease_contention"),
    }
