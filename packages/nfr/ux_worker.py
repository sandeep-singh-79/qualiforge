"""Phase 2.1 Usability & Visual UX Worker: Multi-Viewport, Keyboard Nav & Semantic Rubric."""
from __future__ import annotations

import re
from typing import Any

from packages.core.contracts import UsabilityUxReport, UxAuditItem
from packages.core.safety import validate_target_url
from packages.nfr.http_client import open_target_client


async def run_ux_audit(
    target_url: str,
    env_name: str = "local-sandbox",
    fallback_app: Any | None = None,
) -> UsabilityUxReport:
    """Audit desktop & mobile viewport readiness, keyboard accessibility, and semantic UX."""
    validate_target_url(target_url)
    client, _used_asgi = await open_target_client(target_url, fallback_app=fallback_app)
    async with client:
        resp = await client.get("/")
        html = resp.text

    lower = html.lower()
    items: list[UxAuditItem] = []

    has_lang = bool(re.search(r'<html[^>]+lang=["\'][a-z]{2}', lower))
    items.append(
        UxAuditItem(
            viewport="desktop-1280x800",
            check_name="Document Language & Title",
            severity="critical",
            passed=has_lang and "<title>" in lower,
            detail="lang attribute and <title> present" if (has_lang and "<title>" in lower) else "Missing <html lang> or <title>",
        )
    )

    has_h1 = "<h1" in lower
    items.append(
        UxAuditItem(
            viewport="desktop-1280x800",
            check_name="Primary Heading Hierarchy (h1)",
            severity="warning",
            passed=has_h1,
            detail="<h1> landmark detected" if has_h1 else "No <h1> heading found",
        )
    )

    has_viewport_meta = 'name="viewport"' in lower or "name='viewport'" in lower
    items.append(
        UxAuditItem(
            viewport="mobile-390x844",
            check_name="Mobile Viewport Meta Tag",
            severity="warning",
            passed=has_viewport_meta,
            detail="Responsive viewport meta present" if has_viewport_meta else "Missing <meta name='viewport'> for mobile scaling",
        )
    )

    positive_tabindex = bool(re.search(r'tabindex=["\']?[1-9]\d*', lower))
    buttons = re.findall(r"<button\b[^>]*>(.*?)</button>", html, re.IGNORECASE | re.DOTALL)
    empty_buttons = [b for b in buttons if not re.sub(r"<[^>]+>", "", b).strip()]
    keyboard_ok = (not positive_tabindex) and (len(empty_buttons) == 0)
    items.append(
        UxAuditItem(
            viewport="desktop-1280x800",
            check_name="Keyboard-Only Navigation & Focus Order",
            severity="critical",
            passed=keyboard_ok,
            detail="Natural tab order and labeled buttons" if keyboard_ok else "Positive tabindex or unlabeled button detected",
        )
    )

    critical_failed = any(not i.passed and i.severity == "critical" for i in items)
    passed = not critical_failed
    passed_cnt = sum(1 for i in items if i.passed)
    return UsabilityUxReport(
        target_url=target_url,
        env_name=env_name,
        items=items,
        keyboard_nav_passed=keyboard_ok,
        passed=passed,
        summary=f"{passed_cnt}/{len(items)} static HTML/DOM UX & a11y heuristics passed",
    )
