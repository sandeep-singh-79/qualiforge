"""Tests for 18A Slice 3: Campaigns UI Tab & Release Integration."""
from __future__ import annotations

import httpx
import pytest


def test_campaigns_ui_create_and_run() -> None:
    try:
        ui_up = httpx.get("http://127.0.0.1:3000/", timeout=2.0, trust_env=False).status_code == 200
        be_up = httpx.get("http://127.0.0.1:8000/api/health", timeout=2.0, trust_env=False).status_code == 200
    except httpx.HTTPError:
        ui_up = False
        be_up = False

    if not (ui_up and be_up):
        pytest.skip("UI (:3000) or API (:8000) not running")

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto("http://127.0.0.1:3000/", wait_until="networkidle")
            page.get_by_role("button", name="Campaigns").click()
            page.get_by_role("heading", name="Regression Campaigns & CI Control Plane").wait_for(state="visible", timeout=8000)
            page.get_by_label("Campaign Name").fill("UI E2E Sprint Campaign")
            page.get_by_role("button", name="Create Campaign").click()
            page.get_by_text("UI E2E Sprint Campaign").first.wait_for(state="visible", timeout=5000)
        finally:
            browser.close()
