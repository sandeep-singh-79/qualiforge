"""Phase 1.3 verification: AES-256-GCM storageState, CaptureBundle DLP, Polyfactory, and TDM DB isolation."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from pydantic import BaseModel

from packages.core.safety import TargetNotAllowedError
from packages.runners.ego_bridge import (
    build_capture_bundle,
    decrypt_storage_state,
    generate_encryption_key,
)
from packages.tdm import (
    build_boundary_variants,
    build_synthetic_payloads,
    cleanup_isolated_db,
    isolated_tenant_namespace,
    provision_isolated_db,
)


def test_encrypted_storage_state_roundtrip(tmp_path: Path) -> None:
    key = generate_encryption_key()
    wrong_key = generate_encryption_key()
    state = {"cookies": [{"name": "session", "value": "super-secret-jwt"}], "origins": []}

    bundle = build_capture_bundle(
        run_id="run-ego-1",
        base_url="http://localhost:8100",
        storage_state=state,
        aria_nodes=[
            {"role": "button", "name": "Place Order<!-- inject -->\u200b"},
            {"role": "textbox", "name": "Secret Trap", "hidden": True},
        ],
        har_entries=[
            {"url": "http://localhost:8100/api/checkout", "auth": "Bearer tok-alice", "email": "alice@example.com"},
            {"url": "https://api.stripe.com/v1/charges", "status": 200},
        ],
        encryption_key=key,
        artifact_root=tmp_path / "artifacts",
    )

    enc_bytes = Path(bundle.encrypted_storage_state_path).read_bytes()
    assert b"super-secret-jwt" not in enc_bytes

    decrypted = decrypt_storage_state(Path(bundle.encrypted_storage_state_path), key)
    assert decrypted == state

    with pytest.raises(InvalidTag):
        decrypt_storage_state(Path(bundle.encrypted_storage_state_path), wrong_key)

    aria = json.loads(Path(bundle.aria_tree_path).read_text(encoding="utf-8"))
    assert len(aria) == 1
    assert aria[0]["name"] == "Place Order"

    har_text = Path(bundle.scrubbed_har_path).read_text(encoding="utf-8")
    assert "tok-alice" not in har_text
    assert "alice@example.com" not in har_text
    assert bundle.external_origins_detected == ["https://api.stripe.com"]


def test_capture_bundle_blocks_prod_url(tmp_path: Path) -> None:
    with pytest.raises(TargetNotAllowedError):
        build_capture_bundle(
            run_id="run-bad",
            base_url="https://prod.example.com",
            storage_state={},
            aria_nodes=[],
            har_entries=[],
            encryption_key=generate_encryption_key(),
            artifact_root=tmp_path,
        )


def test_tdm_polyfactory_and_db_snapshot_isolation(tmp_path: Path) -> None:
    class CheckoutItem(BaseModel):
        sku: str
        quantity: int
        coupon: str | None = None

    items = build_synthetic_payloads(CheckoutItem, count=3)
    assert len(items) == 3
    assert all(isinstance(i, CheckoutItem) for i in items)

    boundaries = build_boundary_variants("quantity", "int")
    assert any(b["quantity"] == -1 for b in boundaries)

    # Create a seed DB and isolate two parallel worker copies
    seed_db = tmp_path / "seed.db"
    conn = sqlite3.connect(seed_db)
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT)")
    conn.execute("INSERT INTO users (email) VALUES ('seed@example.com')")
    conn.commit()
    conn.close()

    w1 = provision_isolated_db(seed_db, "run-w1", tmp_path)
    w2 = provision_isolated_db(seed_db, "run-w2", tmp_path)
    assert isolated_tenant_namespace("run-w1", 0) == "tenant_run-w1_w0"

    c1 = sqlite3.connect(w1)
    c1.execute("INSERT INTO users (email) VALUES ('w1@example.com')")
    c1.commit()
    c1.close()

    # Worker 2 and seed DB remain untouched
    c2 = sqlite3.connect(w2)
    rows_w2 = c2.execute("SELECT email FROM users").fetchall()
    c2.close()
    assert rows_w2 == [("seed@example.com",)]

    cleanup_isolated_db(w1)
    cleanup_isolated_db(w2)
    assert not w1.exists()
