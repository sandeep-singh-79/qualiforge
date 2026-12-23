"""ego-lite CaptureBundle bridge + AES-256-GCM encrypted storageState."""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlparse

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from packages.core.contracts import CaptureBundle
from packages.core.safety import HTML_COMMENT_RE, ZERO_WIDTH_RE, scrub_secrets, validate_target_url


def generate_encryption_key() -> bytes:
    """Generate a 256-bit (32-byte) AES-GCM key."""
    return AESGCM.generate_key(bit_length=256)


def encrypt_storage_state(state: dict, out_path: Path, key: bytes) -> Path:
    """Encrypt Playwright/ego-lite storageState with AES-256-GCM."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    plaintext = json.dumps(state).encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext, None)
    out_path.write_bytes(nonce + ciphertext)
    return out_path


def decrypt_storage_state(enc_path: Path, key: bytes) -> dict:
    """Decrypt storageState in memory only (never write plaintext to disk)."""
    raw = enc_path.read_bytes()
    nonce, ciphertext = raw[:12], raw[12:]
    plaintext = AESGCM(key).decrypt(nonce, ciphertext, None)
    return json.loads(plaintext.decode("utf-8"))


def _clean_aria_tree(aria_nodes: list[dict]) -> list[dict]:
    cleaned: list[dict] = []
    for node in aria_nodes:
        if node.get("hidden") or node.get("aria-hidden") is True:
            continue
        name = str(node.get("name", ""))
        name = ZERO_WIDTH_RE.sub("", HTML_COMMENT_RE.sub("", name)).strip()
        cleaned.append({**node, "name": name})
    return cleaned


def _scrub_har_and_detect_origins(har_entries: list[dict], sut_base_url: str) -> tuple[list[dict], list[str]]:
    sut_host = (urlparse(sut_base_url).hostname or "").lower()
    external_origins: set[str] = set()
    scrubbed_entries: list[dict] = []

    for entry in har_entries:
        req_url = str(entry.get("url", ""))
        parsed = urlparse(req_url)
        host = (parsed.hostname or "").lower()
        if host and host != sut_host:
            external_origins.add(f"{parsed.scheme}://{parsed.netloc}")
        raw_entry = json.dumps(entry)
        scrubbed_entries.append(json.loads(scrub_secrets(raw_entry)))

    return scrubbed_entries, sorted(external_origins)


def build_capture_bundle(
    run_id: str,
    base_url: str,
    storage_state: dict,
    aria_nodes: list[dict],
    har_entries: list[dict],
    encryption_key: bytes,
    artifact_root: Path | None = None,
    feature_flags: dict[str, bool] | None = None,
) -> CaptureBundle:
    """Validate target URL, scrub HAR/ARIA, encrypt storageState, and emit CaptureBundle."""
    validate_target_url(base_url)
    run_dir = (artifact_root or Path("artifacts")) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    enc_path = encrypt_storage_state(storage_state, run_dir / "storage_state.enc", encryption_key)
    aria_path = run_dir / "aria_tree.json"
    aria_path.write_text(json.dumps(_clean_aria_tree(aria_nodes), indent=2), encoding="utf-8")

    scrubbed_har, external_origins = _scrub_har_and_detect_origins(har_entries, base_url)
    har_path = run_dir / "scrubbed.har.json"
    har_path.write_text(json.dumps(scrubbed_har, indent=2), encoding="utf-8")

    return CaptureBundle(
        run_id=run_id,
        base_url=base_url,
        feature_flags=feature_flags or {},
        encrypted_storage_state_path=str(enc_path),
        aria_tree_path=str(aria_path),
        scrubbed_har_path=str(har_path),
        external_origins_detected=external_origins,
    )
