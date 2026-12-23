"""EnvironmentProfile persistence and allowlist validation helpers."""
from __future__ import annotations

import json
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from packages.core.contracts import EnvironmentProfile
from packages.core.models import EnvironmentRow, _now
from packages.core.safety import validate_target_url


def _row_to_profile(row: EnvironmentRow) -> EnvironmentProfile:
    try:
        flags = json.loads(row.feature_flags_json or "{}")
        if not isinstance(flags, dict):
            flags = {}
    except json.JSONDecodeError:
        flags = {}
    return EnvironmentProfile(
        name=row.name,
        base_url=row.base_url,
        openapi_url=row.openapi_url,
        feature_flags={str(k): bool(v) for k, v in flags.items()},
        auth_persona=row.auth_persona,
        health_path=row.health_path or "/health",
        is_default=row.is_default,
        is_prod=bool(getattr(row, "is_prod", False)),
    )


def ensure_default_environment(engine: Engine) -> None:
    with Session(engine) as session:
        rows = session.exec(select(EnvironmentRow).order_by(EnvironmentRow.name)).all()
        if not rows:
            session.add(
                EnvironmentRow(
                    name="local-sandbox",
                    base_url="http://localhost:8100",
                    openapi_url="http://localhost:8100/openapi.json",
                    feature_flags_json=json.dumps({"promo_codes": True}),
                    auth_persona="standard_user",
                    health_path="/health",
                    is_default=True,
                )
            )
            session.commit()
            return
        if not any(r.is_default for r in rows):
            fallback = next((r for r in rows if r.name == "local-sandbox"), rows[0])
            fallback.is_default = True
            session.commit()


def list_environments(engine: Engine) -> list[EnvironmentProfile]:
    ensure_default_environment(engine)
    with Session(engine) as session:
        rows = session.exec(select(EnvironmentRow).order_by(EnvironmentRow.is_default.desc(), EnvironmentRow.name)).all()
        return [_row_to_profile(r) for r in rows]


def get_environment(engine: Engine, name: str) -> EnvironmentProfile | None:
    ensure_default_environment(engine)
    with Session(engine) as session:
        row = session.exec(select(EnvironmentRow).where(EnvironmentRow.name == name)).first()
        return _row_to_profile(row) if row else None


def upsert_environment(engine: Engine, profile: EnvironmentProfile) -> EnvironmentProfile:
    validate_target_url(profile.base_url)
    if profile.openapi_url:
        validate_target_url(profile.openapi_url)

    ensure_default_environment(engine)
    with Session(engine) as session:
        if profile.is_default:
            for other in session.exec(select(EnvironmentRow)).all():
                other.is_default = False

        row = session.exec(select(EnvironmentRow).where(EnvironmentRow.name == profile.name)).first()
        if row is None:
            row = EnvironmentRow(
                name=profile.name,
                base_url=profile.base_url.rstrip("/"),
                openapi_url=profile.openapi_url.rstrip("/") if profile.openapi_url else None,
                feature_flags_json=json.dumps(profile.feature_flags),
                auth_persona=profile.auth_persona,
                health_path=profile.health_path or "/health",
                is_default=profile.is_default,
                is_prod=profile.is_prod,
            )
            session.add(row)
        else:
            row.base_url = profile.base_url.rstrip("/")
            row.openapi_url = profile.openapi_url.rstrip("/") if profile.openapi_url else None
            row.feature_flags_json = json.dumps(profile.feature_flags)
            row.auth_persona = profile.auth_persona
            row.health_path = profile.health_path or "/health"
            row.is_default = profile.is_default
            row.is_prod = profile.is_prod
            row.updated_at = _now()

        session.commit()
        session.refresh(row)
        return _row_to_profile(row)


def set_default_environment(engine: Engine, name: str) -> EnvironmentProfile | None:
    ensure_default_environment(engine)
    with Session(engine) as session:
        target = session.exec(select(EnvironmentRow).where(EnvironmentRow.name == name)).first()
        if target is None:
            return None
        for row in session.exec(select(EnvironmentRow)).all():
            row.is_default = row.name == name
        target.updated_at = _now()
        session.commit()
        session.refresh(target)
        return _row_to_profile(target)


def delete_environment(engine: Engine, name: str) -> bool:
    ensure_default_environment(engine)
    with Session(engine) as session:
        row = session.exec(select(EnvironmentRow).where(EnvironmentRow.name == name)).first()
        if row is None:
            return False
        if row.is_default:
            raise ValueError(f"Cannot delete active default environment '{name}'; set another default first.")
        session.delete(row)
        session.commit()
        return True
