"""Blocking axe-core and keyboard checks against the running classic (/) and IA (/v2) routes."""
from __future__ import annotations

from pathlib import Path

import pytest

from packages.core.contracts import UxDeepFlowResult, UxDeepViolation
from packages.nfr.ux_deep_worker import passes_ux_deep_gate
from tests.ui_runtime import require_ui_runtime

WEB_BASE = "http://127.0.0.1:3000"
AXE_JS = Path(__file__).resolve().parents[1] / "apps" / "web" / "node_modules" / "axe-core" / "axe.min.js"
AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]
KEYBOARD_TAB_PRESSES = 8
VIEWPORT = "desktop-1280x800"
DESKTOP_VIEWPORT = {"width": 1280, "height": 800}
NARROW_VIEWPORT = {"width": 390, "height": 844}


def _run_axe(page, route: str, viewport_label: str = VIEWPORT) -> list[UxDeepViolation]:
    assert AXE_JS.exists(), f"axe-core not installed at {AXE_JS}; run npm --prefix apps/web ci"
    page.add_script_tag(path=str(AXE_JS))
    raw = page.evaluate(
        """async (tags) => {
            const result = await window.axe.run(document, { runOnly: { type: 'tag', values: tags } });
            return result.violations.map((v) => ({
                id: v.id,
                impact: v.impact,
                help: v.help,
                selector: (v.nodes[0] && v.nodes[0].target.join(' ')) || '',
            }));
        }""",
        AXE_TAGS,
    )
    return [
        UxDeepViolation(
            rule_id=item["id"],
            # axe reports a null impact for some rules; treat them as moderate so they are visible but not blocking
            impact=item["impact"] or "moderate",
            flow=route,
            viewport=viewport_label,
            selector=item["selector"],
            summary=item["help"],
        )
        for item in raw
    ]


def _keyboard_focus_stops(page) -> list[bool]:
    """Tab through the page and record whether each app stop is a visible focused element.

    In dev mode the Next.js overlay (nextjs-portal) sits at the end of the document, so Tab wraps
    through <body> after it. Those two steps are skipped only when they follow each other. Any other
    focus loss on <body> is an app stop and fails.
    """
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    stops: list[bool] = []
    after_overlay = False
    presses = 0
    while len(stops) < KEYBOARD_TAB_PRESSES and presses < KEYBOARD_TAB_PRESSES * 3:
        presses += 1
        page.keyboard.press("Tab")
        kind = page.evaluate(
            """() => {
                const el = document.activeElement;
                if (!el || el === document.body) return 'body';
                if (el.closest('nextjs-portal')) return 'overlay';
                const rect = el.getBoundingClientRect();
                return rect.width > 0 && rect.height > 0 ? 'visible' : 'hidden';
            }"""
        )
        if kind == "overlay":
            after_overlay = True
            continue
        if kind == "body" and after_overlay:
            after_overlay = False
            continue
        after_overlay = False
        stops.append(kind == "visible")
    return stops


@pytest.mark.parametrize("route", ["/", "/v2"])
def test_route_passes_axe_and_keyboard_gate(route: str) -> None:
    require_ui_runtime()
    _check_page(route, DESKTOP_VIEWPORT, opener=None)


def _open_v2_test_design(page) -> None:
    from playwright.sync_api import expect

    page.get_by_role("button", name="Run Center", exact=True).click()
    page.get_by_role("button", name="Start Run", exact=True).click()
    expect(page.get_by_role("button", name="View Results →")).to_be_visible(timeout=60000)
    page.get_by_role("button", name="Test Plan & Design", exact=True).click()
    expect(page.get_by_role("heading", name="Risk Plan & Test Cases")).to_be_visible()


def _open_classic_proposals(page) -> None:
    from playwright.sync_api import expect

    page.get_by_role("button", name="Verification Wizard").click()
    page.get_by_role("button", name="Run Verification Pipeline").first.click()
    expect(page.get_by_role("status").filter(has_text="finished with status")).to_be_visible(timeout=60000)
    proposals_tab = page.get_by_role("button", name="5. Test Proposals")
    expect(proposals_tab).to_be_enabled()
    proposals_tab.click()
    expect(page.get_by_role("heading", name="Test Proposals")).to_be_visible()


@pytest.mark.parametrize(
    ("route", "opener", "viewport"),
    [
        ("/v2", _open_v2_test_design, DESKTOP_VIEWPORT),
        ("/v2", _open_v2_test_design, NARROW_VIEWPORT),
        ("/", _open_classic_proposals, DESKTOP_VIEWPORT),
        ("/", _open_classic_proposals, NARROW_VIEWPORT),
    ],
    ids=["v2-test-design-desktop", "v2-test-design-narrow", "classic-proposals-desktop", "classic-proposals-narrow"],
)
def test_generation_gap_views_pass_axe_and_keyboard_gate(route: str, opener, viewport: dict) -> None:
    require_ui_runtime()
    _check_page(route, viewport, opener=opener)


def _check_page(route: str, viewport: dict, opener) -> None:
    from playwright.sync_api import sync_playwright

    label = f"{route}@{viewport['width']}"
    viewport_name = "desktop-1280x800" if viewport["width"] == DESKTOP_VIEWPORT["width"] else "mobile-390x844"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport=viewport)
            page.goto(f"{WEB_BASE}{route}", wait_until="networkidle")
            if opener is not None:
                opener(page)
            violations = _run_axe(page, label, viewport_label=viewport_name)
            stops = _keyboard_focus_stops(page)
        finally:
            browser.close()

    visible_stops = sum(1 for ok in stops if ok)
    flow = UxDeepFlowResult(
        flow=label,
        viewport=viewport_name,
        keyboard_steps=visible_stops,
        focus_visible_passed=visible_stops == KEYBOARD_TAB_PRESSES,
        accessible_names_passed=not any(v.rule_id == "button-name" for v in violations),
        axe_violations=violations,
        passed=visible_stops == KEYBOARD_TAB_PRESSES,
    )
    gate_passed, critical_count, serious_count = passes_ux_deep_gate([flow])
    blocking = [v for v in violations if v.impact in {"critical", "serious"}]
    assert critical_count == 0 and serious_count == 0, (
        f"{label}: blocking axe violations: {[(v.rule_id, v.impact, v.selector) for v in blocking]}"
    )
    assert flow.focus_visible_passed, f"{label}: keyboard Tab stops without a visible focused element: {stops}"
    assert gate_passed, f"{label}: UX deep gate failed for keyboard/axe results"

