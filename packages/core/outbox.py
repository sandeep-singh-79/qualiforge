"""Crash-safe SyncOutbox dispatcher with retry & dead-letter handling."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Awaitable, Callable

from sqlalchemy import or_, update
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from packages.core.models import ConnectorIdempotency, SyncOutbox


def build_idempotency_key(target_system: str, operation: str, entity_key: str, payload: dict) -> str:
    """Build canonical deterministic idempotency key for external writes."""
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]
    return f"{target_system.strip().lower()}:{operation.strip().lower()}:{entity_key.strip()}:{digest}"


def enqueue_sync(
    engine: Engine,
    idempotency_key: str,
    target_system: str,
    operation: str,
    payload: dict,
    semantic_key: str | None = None,
) -> SyncOutbox:
    with Session(engine) as session:
        existing = session.exec(
            select(SyncOutbox).where(SyncOutbox.idempotency_key == idempotency_key)
        ).first()
        if existing:
            return existing
        if semantic_key:
            sem_existing = session.exec(
                select(SyncOutbox).where(
                    SyncOutbox.target_system == target_system,
                    SyncOutbox.operation == operation,
                    SyncOutbox.semantic_key == semantic_key,
                    SyncOutbox.status.in_(["pending", "processing", "sent"]),  # type: ignore[attr-defined]
                )
            ).first()
            if sem_existing:
                return sem_existing
        row = SyncOutbox(
            idempotency_key=idempotency_key,
            semantic_key=semantic_key,
            target_system=target_system,
            operation=operation,
            payload_json=json.dumps(payload, default=str),
            status="pending",
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return row


async def flush_outbox(
    engine: Engine,
    sender: Callable[[SyncOutbox], Awaitable[str]],
    operation: str | None = None,
    idempotency_key: str | None = None,
    stale_after_seconds: int = 300,
) -> list[dict]:
    """Dispatch pending/failed (and stale processing) outbox items with atomic claim before side effects."""
    now_utc = datetime.now(timezone.utc)
    stale_cutoff = now_utc - timedelta(seconds=max(0, stale_after_seconds))

    claimed_ids: list[str] = []
    with Session(engine) as session:
        # Recover stale processing rows left behind by crashed/killed workers
        stale_stmt = select(SyncOutbox).where(
            SyncOutbox.status == "processing",
            or_(
                SyncOutbox.processing_started_at.is_(None),  # type: ignore[union-attr]
                SyncOutbox.processing_started_at <= stale_cutoff,  # type: ignore[operator]
            ),
        )
        if operation is not None:
            stale_stmt = stale_stmt.where(SyncOutbox.operation == operation)
        if idempotency_key is not None:
            stale_stmt = stale_stmt.where(SyncOutbox.idempotency_key == idempotency_key)
        for stale_row in session.exec(stale_stmt).all():
            stale_row.attempts += 1
            stale_row.last_error = "Recovered stale processing lease"
            stale_row.processing_started_at = None
            stale_row.status = "dead_letter" if stale_row.attempts >= stale_row.max_attempts else "failed"
            session.add(stale_row)
        session.commit()

        stmt = select(SyncOutbox).where(SyncOutbox.status.in_(["pending", "failed"]))  # type: ignore[attr-defined]
        if operation is not None:
            stmt = stmt.where(SyncOutbox.operation == operation)
        if idempotency_key is not None:
            stmt = stmt.where(SyncOutbox.idempotency_key == idempotency_key)
        candidates = session.exec(stmt).all()
        for cand in candidates:
            upd = (
                update(SyncOutbox)
                .where(SyncOutbox.id == cand.id)
                .where(SyncOutbox.status.in_(["pending", "failed"]))  # type: ignore[attr-defined]
                .values(status="processing", processing_started_at=now_utc)
            )
            res = session.exec(upd)  # type: ignore[call-overload]
            if getattr(res, "rowcount", 0) == 1:
                claimed_ids.append(cand.id)
        session.commit()

    results: list[dict] = []
    for row_id in claimed_ids:
        with Session(engine) as session:
            row = session.get(SyncOutbox, row_id)
            if row is None:
                continue
            session.expunge(row)
        try:
            ext_id = await sender(row)
            with Session(engine) as session:
                db_row = session.get(SyncOutbox, row_id)
                if db_row is None:
                    continue
                db_row.status = "sent"
                db_row.external_id = str(ext_id)
                db_row.processing_started_at = None
                db_row.attempts += 1
                db_row.last_error = None
                session.add(db_row)
                session.commit()
                results.append(
                    {"idempotency_key": db_row.idempotency_key, "status": "sent", "external_id": db_row.external_id}
                )
        except Exception as exc:  # noqa: BLE001
            with Session(engine) as session:
                db_row = session.get(SyncOutbox, row_id)
                if db_row is None:
                    continue
                db_row.attempts += 1
                db_row.last_error = str(exc)
                db_row.processing_started_at = None
                db_row.status = "dead_letter" if db_row.attempts >= db_row.max_attempts else "failed"
                session.add(db_row)
                session.commit()
                results.append(
                    {"idempotency_key": db_row.idempotency_key, "status": db_row.status, "error": db_row.last_error}
                )
    return results


def replay_dead_letter_outbox(engine: Engine, idempotency_key: str | None = None) -> int:
    """Reset dead_letter/failed/stale processing outbox items back to pending for safe replay."""
    with Session(engine) as session:
        stmt = select(SyncOutbox).where(SyncOutbox.status.in_(["dead_letter", "failed", "processing"]))  # type: ignore[attr-defined]
        if idempotency_key is not None:
            stmt = stmt.where(SyncOutbox.idempotency_key == idempotency_key)
        rows = session.exec(stmt).all()
        for row in rows:
            row.status = "pending"
            row.attempts = 0
            row.last_error = None
            row.processing_started_at = None
        session.commit()
        return len(rows)


def get_connector_external_id(engine: Engine, provider: str, idempotency_key: str) -> str | None:
    """Look up a persisted external ID for a connector idempotency key across restarts."""
    with Session(engine) as session:
        row = session.exec(
            select(ConnectorIdempotency).where(
                ConnectorIdempotency.provider == provider,
                ConnectorIdempotency.idempotency_key == idempotency_key,
            )
        ).first()
        return row.external_id if row else None


def save_connector_external_id(engine: Engine, provider: str, idempotency_key: str, external_id: str) -> None:
    """Persist an external ID mapping keyed by (provider, idempotency_key)."""
    with Session(engine) as session:
        existing = session.exec(
            select(ConnectorIdempotency).where(
                ConnectorIdempotency.provider == provider,
                ConnectorIdempotency.idempotency_key == idempotency_key,
            )
        ).first()
        if existing:
            if existing.external_id != external_id:
                existing.external_id = external_id
                session.add(existing)
                session.commit()
            return
        session.add(
            ConnectorIdempotency(
                provider=provider,
                idempotency_key=idempotency_key,
                external_id=external_id,
            )
        )
        session.commit()
