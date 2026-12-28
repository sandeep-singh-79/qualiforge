"""Phase 2.1 Deep UX & Accessibility Worker: Playwright + Axe + visual/layout baseline diffs."""
from __future__ import annotations

import asyncio
import inspect
import json
import shutil
import socket
import threading
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

from packages.core.contracts import (
    UsabilityUxDeepReport,
    UxDeepFlowResult,
    UxDeepViolation,
)
from packages.core.safety import validate_target_url


class PlaywrightUnavailableError(RuntimeError):
    """Raised when Playwright browser runtime is not installed."""


MAX_A11Y_CRITICAL = 0
MAX_A11Y_SERIOUS = 0


def passes_ux_deep_gate(
    flow_results: list[UxDeepFlowResult],
    *,
    max_critical: int = MAX_A11Y_CRITICAL,
    max_serious: int = MAX_A11Y_SERIOUS,
    require_keyboard_smoke: bool = True,
) -> tuple[bool, int, int]:
    all_violations = [v for f in flow_results for v in f.axe_violations]
    critical_count = sum(1 for v in all_violations if v.impact == "critical")
    serious_count = sum(1 for v in all_violations if v.impact == "serious")
    keyboard_smoke_passed = any(f.keyboard_steps > 0 for f in flow_results)
    passed = (
        bool(flow_results)
        and all(f.passed for f in flow_results)
        and critical_count <= max_critical
        and serious_count <= max_serious
        and (keyboard_smoke_passed or not require_keyboard_smoke)
    )
    return passed, critical_count, serious_count


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _slugify(value: str) -> str:
    chars = [c.lower() if c.isalnum() else "-" for c in value]
    return "".join(chars).strip("-") or "root"


def _start_fallback_server(fallback_app: Any, port: int) -> tuple[Any, threading.Thread]:
    try:
        import uvicorn
    except ModuleNotFoundError as exc:
        raise PlaywrightUnavailableError(
            "uvicorn is required to run deep UX audits against in-process fallback_app targets."
        ) from exc

    config = uvicorn.Config(fallback_app, host="127.0.0.1", port=port, log_level="error", access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return server, thread


async def _ensure_http_up(base_url: str, timeout_sec: float = 6.0) -> bool:
    deadline = time.time() + timeout_sec
    async with httpx.AsyncClient(timeout=1.0, trust_env=False) as client:
        while time.time() < deadline:
            try:
                resp = await client.get(f"{base_url.rstrip('/')}/health")
                if resp.status_code < 500:
                    return True
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.15)
    return False


def _compute_visual_diff_pct(current: Path, baseline: Path) -> float:
    try:
        from PIL import Image, ImageChops  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        cur = current.read_bytes()
        base = baseline.read_bytes()
        if not cur and not base:
            return 0.0
        max_len = max(len(cur), len(base))
        mismatch = sum(1 for i in range(min(len(cur), len(base))) if cur[i] != base[i]) + abs(len(cur) - len(base))
        return round((mismatch / max_len) * 100.0, 3)

    with Image.open(current).convert("RGBA") as cur_img, Image.open(baseline).convert("RGBA") as base_img:
        if cur_img.size != base_img.size:
            return 100.0
        diff = ImageChops.difference(cur_img, base_img)
        histogram = diff.histogram()
        total_channels = cur_img.size[0] * cur_img.size[1] * 4 * 255
        changed = sum((idx % 256) * value for idx, value in enumerate(histogram))
        pct = (changed / total_channels) * 100.0 if total_channels > 0 else 0.0
        return round(max(0.0, min(100.0, pct)), 3)


def _compute_layout_diff_pct(current_layout: list[dict[str, Any]], baseline_layout: list[dict[str, Any]]) -> float:
    def _index(rows: list[dict[str, Any]]) -> dict[str, tuple[int, int, int, int]]:
        out: dict[str, tuple[int, int, int, int]] = {}
        for row in rows:
            key = str(row.get("key") or "")
            rect = row.get("rect") if isinstance(row.get("rect"), dict) else {}
            out[key] = (
                int(rect.get("x", 0)),
                int(rect.get("y", 0)),
                int(rect.get("w", 0)),
                int(rect.get("h", 0)),
            )
        return out

    left = _index(current_layout)
    right = _index(baseline_layout)
    keys = set(left) | set(right)
    if not keys:
        return 0.0
    changed = sum(1 for k in keys if left.get(k) != right.get(k))
    return round((changed / len(keys)) * 100.0, 2)


def _vision_rubric_summary(visual_diff_pct: float, layout_diff_pct: float) -> str:
    if visual_diff_pct < 0.8 and layout_diff_pct < 5.0:
        return "Vision rubric: stable visual parity with baseline."
    if visual_diff_pct < 2.5 and layout_diff_pct < 12.0:
        return "Vision rubric: minor visual/layout drift, review recommended."
    return "Vision rubric: significant visual/layout drift detected."


async def _execute_browser_audit(
    target_url: str,
    flows: list[str],
    run_axe: bool,
    fallback_app: Any | None = None,
    artifact_dir: Path | None = None,
    baseline_dir: Path | None = None,
    run_vision_rubric: bool = True,
) -> list[UxDeepFlowResult]:
    """Run headless Chromium Playwright + axe-core checks across flows and viewports."""
    try:
        from playwright.async_api import async_playwright
    except ModuleNotFoundError as exc:
        raise PlaywrightUnavailableError(
            "Playwright runtime is not installed in .venv. Install 'playwright' and Chromium browsers to run deep UX audits."
        ) from exc

    out_dir = artifact_dir or Path("artifacts")
    base_dir = baseline_dir or (out_dir.parent / "ux_baselines")
    out_dir.mkdir(parents=True, exist_ok=True)
    base_dir.mkdir(parents=True, exist_ok=True)

    viewports: list[tuple[str, dict[str, int]]] = [
        ("desktop-1280x800", {"width": 1280, "height": 800}),
        ("mobile-390x844", {"width": 390, "height": 844}),
    ]
    results: list[UxDeepFlowResult] = []
    base = target_url.rstrip("/")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            for vp_name, vp_size in viewports:
                context = await browser.new_context(viewport=vp_size)
                # Blast-radius guardrail: block external third-party SaaS requests from firing live
                # Register before _fulfill_from_asgi (Playwright evaluates routes in reverse order).
                async def _block_external_saas(route: Any) -> None:
                    req_url = route.request.url
                    if req_url.startswith(base) or req_url.startswith(("data:", "blob:", "about:")):
                        await route.fallback()
                    else:
                        await route.abort()

                await context.route("**/*", _block_external_saas)

                if fallback_app is not None and base == "http://localhost:8100":
                    async def _fulfill_from_asgi(route: Any) -> None:
                        req_path = route.request.url.removeprefix(base) or "/"
                        async with httpx.AsyncClient(
                            transport=httpx.ASGITransport(app=fallback_app),
                            base_url=base,
                        ) as asgi_client:
                            resp = await asgi_client.request(route.request.method, req_path)
                        await route.fulfill(
                            status=resp.status_code,
                            headers={"content-type": resp.headers.get("content-type", "text/html")},
                            body=resp.content,
                        )

                    await context.route(f"{base}/**", _fulfill_from_asgi)
                page = await context.new_page()
                for flow in flows:
                    url = f"{base}{flow if flow.startswith('/') else '/' + flow}"
                    await page.goto(url, wait_until="domcontentloaded")

                    focus_tags: list[str] = []
                    focus_visible_ok = True
                    for _ in range(5):
                        await page.keyboard.press("Tab")
                        info = await page.evaluate(
                            """() => {
                                const el = document.activeElement;
                                if (!el || el === document.body) return null;
                                const style = window.getComputedStyle(el);
                                const outlineVisible = style.outlineStyle !== 'none' && parseFloat(style.outlineWidth || '0') > 0;
                                const boxShadowVisible = style.boxShadow && style.boxShadow !== 'none';
                                const borderVisible = parseFloat(style.borderWidth || '0') > 0 && style.borderStyle !== 'none';
                                const focusVisiblePseudo = typeof el.matches === 'function' && el.matches(':focus-visible');
                                const hasVisibleFocus = Boolean(outlineVisible || boxShadowVisible || borderVisible || focusVisiblePseudo);
                                return { tag: el.tagName, hasVisibleFocus };
                            }"""
                        )
                        if info:
                            focus_tags.append(info["tag"])
                            if not info["hasVisibleFocus"]:
                                focus_visible_ok = False

                    unnamed_count = await page.evaluate(
                        """() => {
                            const els = Array.from(document.querySelectorAll('button, a[href], input, select'));
                            return els.filter(el => {
                                const label = (el.getAttribute('aria-label') || el.textContent || el.getAttribute('placeholder') || '').trim();
                                return !label;
                            }).length;
                        }"""
                    )
                    names_ok = unnamed_count == 0

                    violations: list[UxDeepViolation] = []
                    if run_axe:
                        axe_js = Path(__file__).resolve().parent.parent.parent / "apps" / "web" / "node_modules" / "axe-core" / "axe.min.js"
                        has_axe = await page.evaluate("() => Boolean(window.axe)")
                        if not has_axe and axe_js.exists():
                            await page.add_script_tag(path=str(axe_js))
                        axe_raw = await page.evaluate(
                            """async () => {
                                if (!window.axe) return { missingAxe: true, violations: [] };
                                return await window.axe.run();
                            }"""
                        )
                        if axe_raw.get("missingAxe"):
                            violations.append(
                                UxDeepViolation(
                                    rule_id="axe-runtime-not-loaded",
                                    impact="serious",
                                    flow=flow,
                                    viewport=vp_name,  # type: ignore[arg-type]
                                    selector="",
                                    summary="run_axe=true but window.axe is unavailable at runtime; deep audit cannot verify axe violations.",
                                )
                            )
                        for v in axe_raw.get("violations", []):
                            impact = v.get("impact", "moderate")
                            if impact not in {"critical", "serious", "moderate", "minor"}:
                                impact = "moderate"
                            nodes = v.get("nodes", [])
                            sel = str((nodes[0].get("target") or [""])[0]) if nodes else ""
                            violations.append(
                                UxDeepViolation(
                                    rule_id=str(v.get("id", "axe-rule")),
                                    impact=impact,
                                    flow=flow,
                                    viewport=vp_name,  # type: ignore[arg-type]
                                    selector=sel,
                                    summary=str(v.get("help", v.get("description", "Accessibility violation"))),
                                )
                            )

                    flow_slug = _slugify(flow)
                    screen_name = f"{flow_slug}_{vp_name}.png"
                    layout_name = f"{flow_slug}_{vp_name}_layout.json"
                    screenshot_path = out_dir / screen_name
                    layout_path = out_dir / layout_name
                    baseline_screenshot = base_dir / screen_name
                    baseline_layout = base_dir / layout_name
                    await page.screenshot(path=str(screenshot_path), full_page=True)
                    current_layout = await page.evaluate(
                        """() => {
                            const selectors = Array.from(document.querySelectorAll('h1,h2,h3,button,a[href],input,select,[role="button"],[data-testid]')).slice(0, 180);
                            return selectors.map((el, idx) => {
                                const r = el.getBoundingClientRect();
                                const key = `${el.tagName.toLowerCase()}#${el.id || ''}.${(el.className || '').toString().split(' ').slice(0,2).join('.')}:${idx}`;
                                return { key, rect: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) } };
                            });
                        }"""
                    )
                    layout_path.write_text(json.dumps(current_layout, indent=2), encoding="utf-8")

                    visual_diff_pct = 0.0
                    layout_diff_pct = 0.0
                    if baseline_screenshot.exists() and baseline_layout.exists():
                        baseline_layout_data = json.loads(baseline_layout.read_text(encoding="utf-8"))
                        if isinstance(baseline_layout_data, list):
                            layout_diff_pct = _compute_layout_diff_pct(current_layout, baseline_layout_data)
                        visual_diff_pct = _compute_visual_diff_pct(screenshot_path, baseline_screenshot)
                    else:
                        baseline_layout.write_text(json.dumps(current_layout, indent=2), encoding="utf-8")
                        shutil.copyfile(screenshot_path, baseline_screenshot)
                    shutil.copyfile(layout_path, baseline_layout)
                    shutil.copyfile(screenshot_path, baseline_screenshot)
                    rubric = _vision_rubric_summary(visual_diff_pct, layout_diff_pct) if run_vision_rubric else "Vision rubric hook disabled."

                    blocking = any(v.impact in {"critical", "serious"} for v in violations)
                    flow_passed = (len(focus_tags) > 0) and focus_visible_ok and names_ok and (not blocking)
                    results.append(
                        UxDeepFlowResult(
                            flow=flow,
                            viewport=vp_name,  # type: ignore[arg-type]
                            keyboard_steps=len(focus_tags),
                            focus_visible_passed=focus_visible_ok,
                            accessible_names_passed=names_ok,
                            axe_violations=violations,
                            screenshot_path=str(screenshot_path),
                            baseline_screenshot_path=str(baseline_screenshot),
                            visual_diff_pct=visual_diff_pct,
                            layout_diff_pct=layout_diff_pct,
                            vision_rubric_summary=rubric,
                            passed=flow_passed,
                        )
                    )
                await context.close()
        finally:
            await browser.close()

    return results


async def run_ux_deep_audit(
    target_url: str,
    env_name: str = "local-sandbox",
    fallback_app: Any | None = None,
    artifact_dir: Path | None = None,
    flows: list[str] | None = None,
    run_axe: bool = True,
    run_id: str | None = None,
    run_vision_rubric: bool = True,
) -> UsabilityUxDeepReport:
    """Execute Playwright + axe-core deep UX/a11y audit with screenshot and visual/layout baseline diffing."""
    validate_target_url(target_url)
    resolved_run_id = run_id or f"uxdeep-{uuid4().hex[:8]}"
    target_flows = flows or ["/"]
    if len(target_flows) > 20:
        raise ValueError("Too many flows for UX deep audit (max 20).")
    if any(len(flow) > 256 for flow in target_flows):
        raise ValueError("One or more flow paths are too long (max 256 chars).")
    out_dir = artifact_dir or (Path("artifacts") / resolved_run_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    baseline_dir = out_dir.parent / "ux_baselines"
    baseline_dir.mkdir(parents=True, exist_ok=True)

    flow_results: list[UxDeepFlowResult]
    try:
        sig = inspect.signature(_execute_browser_audit).parameters
        kwargs: dict[str, Any] = {}
        if "fallback_app" in sig:
            kwargs["fallback_app"] = fallback_app
        if "artifact_dir" in sig:
            kwargs["artifact_dir"] = out_dir
        if "baseline_dir" in sig:
            kwargs["baseline_dir"] = baseline_dir
        if "run_vision_rubric" in sig:
            kwargs["run_vision_rubric"] = run_vision_rubric
        flow_results = await _execute_browser_audit(target_url, target_flows, run_axe, **kwargs)
    except Exception as exc:
        should_try_fallback = (
            fallback_app is not None
            and target_url.rstrip("/") == "http://localhost:8100"
            and any(
                marker in str(exc).lower()
                for marker in (
                    "connection refused",
                    "err_connection_refused",
                    "net::err_connection_refused",
                    "timeout",
                    "net::err_timed_out",
                )
            )
        )
        if not should_try_fallback:
            raise

        fallback_port = _find_free_port()
        fallback_server, fallback_thread = _start_fallback_server(fallback_app, fallback_port)
        try:
            effective_target_url = f"http://127.0.0.1:{fallback_port}"
            if not await _ensure_http_up(effective_target_url):
                raise RuntimeError("Fallback app server failed to start for deep UX audit.")
            flow_results = await _execute_browser_audit(
                effective_target_url,
                target_flows,
                run_axe,
                artifact_dir=out_dir,
                baseline_dir=baseline_dir,
                run_vision_rubric=run_vision_rubric,
            )
        finally:
            fallback_server.should_exit = True
            fallback_thread.join(timeout=4.0)

    overall_passed, critical_count, serious_count = passes_ux_deep_gate(flow_results)
    summary_path = out_dir / "ux_deep_summary.json"
    screenshot_artifacts = [f.screenshot_path for f in flow_results if f.screenshot_path]

    report = UsabilityUxDeepReport(
        run_id=resolved_run_id,
        target_url=target_url,
        env_name=env_name,
        overall_passed=overall_passed,
        flows=flow_results,
        axe_critical_count=critical_count,
        axe_serious_count=serious_count,
        artifacts=[str(summary_path), *screenshot_artifacts],
    )
    summary_path.write_text(json.dumps(report.model_dump(), indent=2), encoding="utf-8")
    return report
