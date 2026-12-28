"""S2-01 (#64): the generation gap state is visible on / and /v2, readable, and keyboard-focusable."""
from __future__ import annotations

from tests.ui_runtime import require_ui_runtime

GAP_REASON = "No script generated: no database source configured."


def test_v2_test_design_shows_generation_gaps_keyboard_focusable() -> None:
    require_ui_runtime()

    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto("http://127.0.0.1:3000/v2", wait_until="networkidle")
            page.get_by_role("button", name="Run Center", exact=True).click()
            page.get_by_role("button", name="Start Run", exact=True).click()
            expect(page.get_by_role("button", name="View Results →")).to_be_visible(timeout=60000)
            page.get_by_role("button", name="Test Plan & Design", exact=True).click()

            gaps = page.get_by_role("region", name="Generation gaps")
            expect(gaps).to_be_visible()
            expect(gaps).to_contain_text(GAP_REASON)
            page.get_by_role("button", name="Approve Plan", exact=True).focus()
            page.keyboard.press("Tab")
            assert page.evaluate("document.activeElement?.tagName") == "LI"
            assert page.evaluate("!!document.activeElement.closest('section[aria-label=\"Generation gaps\"]')")
        finally:
            browser.close()


def test_classic_proposals_show_generation_gaps_keyboard_focusable() -> None:
    require_ui_runtime()

    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto("http://127.0.0.1:3000/", wait_until="networkidle")
            page.get_by_role("button", name="Verification Wizard").click()
            page.get_by_role("button", name="Run Verification Pipeline").first.click()
            expect(page.get_by_role("status").filter(has_text="finished with status")).to_be_visible(timeout=60000)
            proposals_tab = page.get_by_role("button", name="5. Test Proposals")
            expect(proposals_tab).to_be_enabled()
            proposals_tab.click()
            expect(page.get_by_role("heading", name="Test Proposals")).to_be_visible()

            gaps = page.get_by_role("region", name="Generation gaps")
            expect(gaps).to_be_visible()
            expect(gaps).to_contain_text(GAP_REASON)
            expect(page.get_by_role("heading", name="SQL QA Tests")).to_have_count(0)
            page.get_by_role("button", name="Re-run this step").focus()
            page.keyboard.press("Tab")
            assert page.evaluate("document.activeElement?.tagName") == "LI"
            assert page.evaluate("!!document.activeElement.closest('section[aria-label=\"Generation gaps\"]')")
        finally:
            browser.close()
