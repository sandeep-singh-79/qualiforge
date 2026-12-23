"""Crash-safe SyncOutbox dispatcher with retry & dead-letter handling."""
from __future__ import annotations

import json
from typing import Awaitable, Callable

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from packages.core.models import SyncOutbox


def enqueue_sync(
    engine: Engine,
    idempotency_key: str,
    target_system: str,
    operation: str,
    payload: dict,
) -> SyncOutbox:
    with Session(engine) as session:
        existing = session.exec(
            select(SyncOutbox).where(SyncOutbox.idempotency_key == idempotency_key)
        ).first()
        if existing:
            return existing
        row = SyncOutbox(
            idempotency_key=idempotency_key,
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
) -> list[dict]:
    """Dispatch pending/failed outbox items (optionally filtered by operation/idempotency_key)."""
    results: list[dict] = []
    with Session(engine) as session:
        stmt = select(SyncOutbox).where(SyncOutbox.status.in_(["pending", "failed"]))
        if operation is not None:
            stmt = stmt.where(SyncOutbox.operation == operation)
        if idempotency_key is not None:
            stmt = stmt.where(SyncOutbox.idempotency_key == idempotency_key)
        rows = session.exec(stmt).all()
        for row in rows:
            try:
                ext_id = await sender(row)
                row.status = "sent"
                row.attempts += 1
                row.last_error = None
                results.append({"idempotency_key": row.idempotency_key, "status": "sent", "external_id": ext_id})
            except Exception as exc:  # noqa: BLE001
                row.attempts += 1
                row.last_error = str(exc)
                row.status = "dead_letter" if row.attempts >= row.max_attempts else "failed"
                results.append({"idempotency_key": row.idempotency_key, "status": row.status, "error": row.last_error})
        session.commit()
    return results
