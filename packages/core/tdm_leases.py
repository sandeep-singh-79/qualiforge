"""Lease management for shared-staging TDM resources."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.engine import Engine
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from packages.core.db import acquire_lease
from packages.core.models import TdmLease


def _utc_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    norm = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return norm.isoformat()


def ensure_lease_row(engine: Engine, resource_key: str) -> TdmLease:
    with Session(engine) as session:
        row = session.get(TdmLease, resource_key)
        if row is None:
            row = TdmLease(id=resource_key, resource_key=resource_key)
            session.add(row)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                row = session.get(TdmLease, resource_key)
            if row is None:
                raise RuntimeError(f"Failed to create lease row for {resource_key}")
            session.refresh(row)
        return row


def checkout_tdm_lease(
    engine: Engine,
    resource_key: str,
    owner_run_id: str,
    *,
    ttl_seconds: int = 900,
) -> dict[str, Any]:
    ensure_lease_row(engine, resource_key)
    acquired = acquire_lease(engine, "tdm_leases", resource_key, owner_run_id, ttl_seconds=ttl_seconds)
    with Session(engine) as session:
        row = session.get(TdmLease, resource_key)
        assert row is not None
        if acquired:
            row.last_run_id = owner_run_id
            row.updated_at = datetime.now(timezone.utc)
            session.add(row)
            session.commit()
            session.refresh(row)
        return {
            "resource_key": resource_key,
            "acquired": acquired,
            "lease_owner": row.lease_owner,
            "lease_expires_at": _utc_iso(row.lease_expires_at),
            "last_cleanup_status": row.last_cleanup_status,
            "last_run_id": row.last_run_id,
        }


def release_tdm_lease(
    engine: Engine,
    resource_key: str,
    owner_run_id: str,
    *,
    cleanup_status: str = "cleaned",
    force: bool = False,
) -> dict[str, Any]:
    ensure_lease_row(engine, resource_key)
    with Session(engine) as session:
        row = session.get(TdmLease, resource_key)
        assert row is not None
        if force:
            session.execute(
                text("UPDATE tdm_leases SET lease_owner = NULL, lease_expires_at = NULL WHERE id = :id"),
                {"id": resource_key},
            )
            released = True
        else:
            result = session.execute(
                text(
                    "UPDATE tdm_leases SET lease_owner = NULL, lease_expires_at = NULL "
                    "WHERE id = :id AND lease_owner = :owner"
                ),
                {"id": resource_key, "owner": owner_run_id},
            )
            released = result.rowcount == 1
            row = session.get(TdmLease, resource_key)
            assert row is not None
        row.last_cleanup_status = cleanup_status if cleanup_status in {"cleaned", "failed"} else "failed"
        row.last_run_id = owner_run_id
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
        session.refresh(row)
        return {
            "resource_key": resource_key,
            "released": released,
            "lease_owner": row.lease_owner,
            "lease_expires_at": _utc_iso(row.lease_expires_at),
            "last_cleanup_status": row.last_cleanup_status,
            "last_run_id": row.last_run_id,
        }


def list_tdm_leases(engine: Engine) -> list[dict[str, Any]]:
    with Session(engine) as session:
        rows = session.exec(select(TdmLease).order_by(TdmLease.resource_key.asc())).all()  # type: ignore[arg-type]
    return [
        {
            "resource_key": row.resource_key,
            "lease_owner": row.lease_owner,
            "lease_expires_at": _utc_iso(row.lease_expires_at),
            "last_cleanup_status": row.last_cleanup_status,
            "last_run_id": row.last_run_id,
            "updated_at": _utc_iso(row.updated_at),
        }
        for row in rows
    ]
