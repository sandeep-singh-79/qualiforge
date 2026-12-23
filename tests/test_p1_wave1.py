"""Tests for P1 Wave 1: Webhook Retry Queue & TDM Endpoints/Persona Masking."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.ext_router import create_extension_router
from apps.api.main import create_api_app


def test_webhook_retry_queue_and_dead_letter(monkeypatch) -> None:
    monkeypatch.setenv("QA_USER_ROLE", "admin")
    attempts_seen: list[str] = []

    async def _flaky_sender(target_url: str, headers: dict[str, str], body: dict) -> int:
        attempts_seen.append(headers["X-QA-Signature"])
        # Succeed on 2nd attempt for run.completed, always fail for dead.event
        if headers["X-QA-Event"] == "dead.event":
            return 503
        return 500 if len(attempts_seen) == 1 else 200

    app = FastAPI()
    app.include_router(create_extension_router(webhook_sender=_flaky_sender))
    client = TestClient(app)

    # SSRF guard on non-HTTPS / metadata / spoofed-localhost webhook target
    for bad_url in (
        "http://169.254.169.254/latest/meta-data",
        "https://169.254.169.254/hook",
        "http://localhost.evil.com/hook",
        "ftp://localhost:8100/hook",
    ):
        bad_wh = client.post(
            "/api/v1/ext/webhooks",
            json={"event_type": "run.completed", "target_url": bad_url, "signing_secret": "s3cr3t"},
        )
        assert bad_wh.status_code == 400, f"Expected 400 for {bad_url}"

    # Register valid allowlisted webhook
    ok_wh = client.post(
        "/api/v1/ext/webhooks",
        json={"event_type": "*", "target_url": "http://localhost:8100/hook", "signing_secret": "s3cr3t"},
    )
    assert ok_wh.status_code == 200

    # Dispatch -> retries once and succeeds on attempt 2
    d1 = client.post(
        "/api/v1/ext/webhooks/dispatch",
        json={"event_type": "run.completed", "payload": {"run_id": "r1"}, "max_attempts": 3},
    )
    assert d1.status_code == 200
    assert d1.json()["deliveries"][0]["status"] == "delivered"
    assert d1.json()["deliveries"][0]["attempts"] == 2
    assert d1.json()["deliveries"][0]["signature"]

    # Dead-letter after exhausting max_attempts
    d2 = client.post(
        "/api/v1/ext/webhooks/dispatch",
        json={"event_type": "dead.event", "payload": {"run_id": "r2"}, "max_attempts": 2},
    )
    assert d2.status_code == 200
    assert d2.json()["deliveries"][0]["status"] == "dead_letter"
    assert d2.json()["deliveries"][0]["attempts"] == 2

    deliveries = client.get("/api/v1/ext/webhooks/deliveries").json()
    assert len(deliveries) == 2


def test_tdm_fixtures_personas_and_reset(tmp_path: Path) -> None:
    api = create_api_app(root_dir=tmp_path)
    client = TestClient(api)

    res = client.get("/api/tdm/fixtures")
    assert res.status_code == 200
    body = res.json()
    assert len(body["personas"]) == 4
    assert all(p["pii_masked"] is True for p in body["personas"])
    assert len(body["fixtures"]) >= 2

    gen = client.post("/api/tdm/fixtures/generate", json={"jira_key": "SHOP-101"})
    assert gen.status_code == 200
    assert len(gen.json()["fixtures"]) == 2
    assert all(f["pii_masked"] is True for f in gen.json()["fixtures"])

    assert client.post("/api/tdm/fixtures/generate", json={"jira_key": "MISSING-999"}).status_code == 404

    reset = client.post("/api/tdm/reset", json={"env_name": "local-sandbox"})
    assert reset.status_code == 200
    assert reset.json()["status"] == "seeded"
    assert reset.json()["personas_seeded"] == 4

    assert client.post("/api/tdm/reset", json={"env_name": "missing-env"}).status_code == 404


def test_traceability_ui_ticket_filter_and_drawer() -> None:
    import httpx
    import pytest

    try:
        ui_up = httpx.get("http://127.0.0.1:3000/", timeout=2.0, trust_env=False).status_code == 200
    except httpx.HTTPError:
        ui_up = False
    if not ui_up:
        pytest.skip("Next.js UI not running on :3000")

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto("http://127.0.0.1:3000/", wait_until="networkidle")
            page.get_by_role("button", name="Traceability").click()
            page.get_by_role("heading", name="Traceability & Artifact Graph").wait_for(state="visible", timeout=8000)
            filter_sel = page.get_by_label("Filter by Jira ticket")
            filter_sel.wait_for(state="visible", timeout=5000)
            options = filter_sel.locator("option").all_text_contents()
            assert any("All Tickets" in o for o in options)
            if len(options) > 1:
                val = filter_sel.locator("option").nth(1).get_attribute("value") or "ALL"
                filter_sel.select_option(val)
            # Click first node button if any persisted artifact exists and verify drawer opens & closes
            node_btn = page.locator("section button").first
            if node_btn.count() > 0:
                node_btn.click()
                drawer = page.get_by_role("region", name="Node detail drawer")
                drawer.wait_for(state="visible", timeout=3000)
                drawer.get_by_role("button", name="Close").click()
                assert drawer.count() == 0
        finally:
            browser.close()
