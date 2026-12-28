from fastapi.testclient import TestClient

from apps.api.main import app
from tests.ui_runtime import require_ui_runtime

ALLOWED_PLANNING_STEP_STATES = {
    "pending",
    "in_progress",
    "running",
    "done",
    "completed",
    "failed",
    "blocked",
}


def test_planning_step_state_vocabulary_contract() -> None:
    client = TestClient(app)
    res = client.post(
        "/api/pipeline/run",
        json={
            "jira_key": "SHOP-101",
            "env_name": "local-sandbox",
            "mode": "hitl",
            "include_nfr": False,
        },
        headers={"X-Role": "qa_lead"},
    )
    assert res.status_code == 200
    run_id = res.json()["run_id"]

    plan_res = client.get(f"/api/planning/current?run_id={run_id}", headers={"X-Role": "qa_lead"})
    assert plan_res.status_code == 200
    plan = plan_res.json()
    assert plan is not None
    steps = plan.get("steps") or []
    assert len(steps) > 0
    for step in steps:
        assert step["state"] in ALLOWED_PLANNING_STEP_STATES


def test_v2_ui_navigation_and_context_bar() -> None:
    require_ui_runtime()

    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()

            # Classic route stays unchanged except sidebar link to /v2
            page.goto("http://127.0.0.1:3000/", wait_until="networkidle")
            page.get_by_role("button", name="Verification Wizard").click()
            page.get_by_label("Execution Mode").select_option("autonomous")
            classic_warning = page.get_by_role("status").filter(has_text="Autonomous mode is on").first
            expect(classic_warning).to_be_visible()
            expect(classic_warning).to_contain_text("External writes are OFF")
            expect(classic_warning).to_have_attribute("tabindex", "0")
            classic_warning.focus()
            assert page.evaluate("document.activeElement?.textContent?.includes('Autonomous mode is on')") is True
            page.get_by_label("Enable autonomous external writes (release_lead/admin only)").check()
            expect(classic_warning).to_contain_text("External writes are ON")
            v2_link = page.get_by_role("link", name="Try v2 UI →")
            expect(v2_link).to_be_visible()
            expect(v2_link).to_have_attribute("href", "/v2")
            expect(page.get_by_text("SaaS Version (v2)")).to_have_count(0)

            page.goto("http://127.0.0.1:3000/v2", wait_until="networkidle")
            page.get_by_label("Global Execution Mode").select_option("autonomous")
            v2_warning = page.get_by_role("status").filter(has_text="Autonomous mode is on").first
            expect(v2_warning).to_be_visible()
            expect(v2_warning).to_contain_text("External writes are OFF")
            expect(v2_warning).to_have_attribute("tabindex", "0")
            v2_warning.focus()
            assert page.evaluate("document.activeElement?.textContent?.includes('Autonomous mode is on')") is True

            # Global Top Context Bar + Classic switcher + Quality & Release first in sidebar
            expect(page.get_by_text("QualiForge").first).to_be_visible()
            expect(page.get_by_role("link", name="← Classic UI")).to_be_visible()
            expect(page.get_by_label("Global Execution Mode")).to_be_visible()
            nav = page.get_by_label("QualiForge v2 navigation")
            expect(nav.get_by_role("button").first).to_have_text("Dashboard")
            expect(page.get_by_role("heading", name="Executive Quality Dashboard")).to_be_visible()
            expect(page.get_by_role("heading", name="A. Release Conditions")).to_be_visible()
            expect(page.get_by_role("heading", name="E. Action Center")).to_be_visible()

            page.get_by_role("button", name="Open Action Center").click()
            expect(page.get_by_role("heading", name="Operational & QA Actions")).to_be_visible()
            expect(page.get_by_label("Filter Action Category")).to_be_visible()

            # Slice 2: Requirements + INVEST + Removed button + Create Story persistence + Hide LOCAL-* toggle
            page.get_by_role("button", name="Requirements", exact=True).click()
            expect(page.get_by_role("heading", name="Requirements & Spec Health")).to_be_visible()
            expect(page.get_by_text("INVEST & Spec Checks")).to_be_visible()
            expect(page.get_by_role("button", name="Removed", exact=True)).to_be_visible()

            page.get_by_role("button", name="Create Story", exact=True).click()
            page.get_by_placeholder("Story summary...").fill("V2 E2E Persisted Story")
            page.get_by_role("button", name="Save Draft to Backlog").click()
            expect(page.get_by_text("V2 E2E Persisted Story").first).to_be_visible()

            hide_local = page.get_by_label("Hide LOCAL-* test stories")
            expect(hide_local).to_be_visible()
            hide_local.check()
            expect(page.get_by_text("V2 E2E Persisted Story")).to_have_count(0)
            hide_local.uncheck()

            # Test Data: verifies /api/tdm/fixtures {personas, fixtures} contract + real domain content
            page.get_by_role("button", name="Test Data", exact=True).click()
            expect(page.get_by_role("heading", name="Datasets & Synthetic Packs")).to_be_visible()
            expect(page.get_by_text("Multi-Role Auth Fixture Pool")).to_be_visible()
            expect(page.locator("[role='alert']:not(#__next-route-announcer__)")).to_have_count(0)

            # Slice 3: Test Plan & Design
            page.get_by_role("button", name="Test Plan & Design", exact=True).click()
            expect(page.get_by_role("heading", name="Risk Plan & Test Cases")).to_be_visible()

            # Slice 4: Run Center (live preflight probe + Start Run -> stays on Live Monitor with 100% progress)
            page.get_by_role("button", name="Run Center", exact=True).click()
            expect(page.get_by_role("heading", name="Launch a QA Run")).to_be_visible()
            expect(page.get_by_role("button", name="Open Swarm Lab")).to_be_visible()
            expect(page.get_by_text("Live target health")).to_be_visible()
            expect(page.get_by_text("probing")).to_have_count(0)

            page.get_by_role("button", name="Start Run", exact=True).click()
            expect(page.get_by_role("heading", name="Run Progress & Events")).to_be_visible()
            expect(page.get_by_role("button", name="Refresh Stream")).to_be_visible()
            expect(page.get_by_role("button", name="View Results →")).to_be_visible()
            expect(page.get_by_text("100%").first).to_be_visible()
            expect(page.get_by_text("Fresh", exact=True)).to_be_visible()

            page.get_by_role("button", name="View Results →").click()
            expect(page.get_by_role("heading", name="Execution Outcomes & Triage")).to_be_visible()
            expect(page.get_by_role("button", name="Optimizer Proposals")).to_be_visible()

            # Campaigns, Release Readiness, Traceability, NFR Specialists & Configs: native v2 views
            page.get_by_role("button", name="Campaigns", exact=True).click()
            expect(page.get_by_role("heading", name="Campaign Planner")).to_be_visible()
            expect(page.get_by_text("Campaign Definitions")).to_be_visible()
            expect(page.locator("[role='alert']:not(#__next-route-announcer__)")).to_have_count(0)

            page.get_by_role("button", name="Release Readiness", exact=True).click()
            expect(page.get_by_role("heading", name="Go / No-Go Control Room")).to_be_visible()
            expect(page.get_by_text("Decision:")).to_be_visible()
            expect(page.locator("[role='alert']:not(#__next-route-announcer__)")).to_have_count(0)

            page.get_by_role("button", name="Traceability", exact=True).click()
            expect(page.get_by_role("heading", name="Requirement-to-Evidence Matrix")).to_be_visible()

            page.get_by_role("button", name="NFR Specialists", exact=True).click()
            expect(page.get_by_role("heading", name="NFR Deep Analysis")).to_be_visible()

            page.get_by_role("button", name="Configs", exact=True).click()
            expect(page.get_by_role("heading", name="Platform Configuration")).to_be_visible()
        finally:
            browser.close()
