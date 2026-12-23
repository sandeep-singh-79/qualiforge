"""Live Site Explorer: inspects allowlisted UI DOM/ARIA and backend OpenAPI before drafting tests."""
from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from packages.connectors.openapi_connector import parse_openapi_spec
from packages.core.contracts import SiteExplorationReport
from packages.core.safety import HTML_COMMENT_RE, ZERO_WIDTH_RE, validate_target_url


class _InteractiveHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.elements: list[dict] = []
        self._current: dict | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"button", "input", "select", "a", "form"}:
            attr_map = {k: (v or "") for k, v in attrs}
            self._current = {
                "tag": tag,
                "id": attr_map.get("id", ""),
                "type": attr_map.get("type", ""),
                "aria_label": attr_map.get("aria-label", ""),
                "placeholder": attr_map.get("placeholder", ""),
                "text": "",
            }

    def handle_data(self, data: str) -> None:
        if self._current is not None:
            cleaned = ZERO_WIDTH_RE.sub("", data).strip()
            if cleaned:
                self._current["text"] = f"{self._current['text']} {cleaned}".strip()

    def handle_endtag(self, tag: str) -> None:
        if self._current is not None and tag == self._current["tag"]:
            self.elements.append(self._current)
            self._current = None


def extract_aut_code_locators(aut_code_root: Path) -> tuple[list[dict], list[str]]:
    """Scan AUT source files (.tsx/.jsx/.html/.py/.js) for deterministic locators & API routes."""
    locators: list[dict] = []
    routes: set[str] = set()
    if not aut_code_root.exists():
        return locators, []
    for file_path in sorted(aut_code_root.rglob("*")):
        if not file_path.is_file() or file_path.suffix not in {".tsx", ".jsx", ".html", ".py", ".js"}:
            continue
        if "node_modules" in file_path.parts or ".venv" in file_path.parts:
            continue
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        for tid in re.findall(r'data-testid=["\']([^"\']+)["\']', text):
            locators.append({"tag": "code-testid", "id": tid, "aria_label": "", "source": str(file_path.name)})
        for el_id in re.findall(r'\bid=["\']([A-Za-z0-9_-]+)["\']', text):
            locators.append({"tag": "code-id", "id": el_id, "aria_label": "", "source": str(file_path.name)})
        for route in re.findall(r'["\'](/api/[a-zA-Z0-9_/:{}-]+)["\']', text):
            routes.add(route)
    return locators, sorted(routes)


def explore_site(
    target_url: str,
    fallback_app: Any = None,
    aut_code_root: Path | None = None,
) -> SiteExplorationReport:
    """Explore allowlisted target_url (UI HTML/ARIA + /openapi.json + optional AUT code locators)."""
    validate_target_url(target_url)
    html_text = ""
    raw_openapi: dict[str, Any] = {}

    if fallback_app is not None:
        client = TestClient(fallback_app)
        html_resp = client.get("/")
        if html_resp.status_code == 200:
            html_text = html_resp.text
        oa_resp = client.get("/openapi.json")
        if oa_resp.status_code == 200:
            raw_openapi = oa_resp.json()
    else:
        with httpx.Client(base_url=target_url, timeout=10.0) as client:
            html_resp = client.get("/")
            if html_resp.status_code == 200:
                html_text = html_resp.text
            for oa_path in ("/openapi.json", "/api/docs/swagger.json", "/swagger.json"):
                oa_resp = client.get(oa_path)
                if oa_resp.status_code == 200:
                    try:
                        raw_openapi = oa_resp.json()
                        break
                    except ValueError:
                        continue

    clean_html = HTML_COMMENT_RE.sub("", html_text)
    parser = _InteractiveHTMLParser()
    parser.feed(clean_html)

    # Map UI -> Backend API calls observed in inline scripts or matching names
    api_summary = parse_openapi_spec(raw_openapi) if raw_openapi else None
    ops = [op.model_dump() for op in api_summary.operations] if api_summary else []
    fetch_paths = sorted(set(re.findall(r'fetch\(["\']([^"\']+)["\']', clean_html)))
    links = [f"UI -> {p}" for p in fetch_paths]
    elements = list(parser.elements)
    if aut_code_root is not None:
        code_locs, code_routes = extract_aut_code_locators(aut_code_root)
        elements.extend(code_locs)
        for r in code_routes:
            link = f"CODE -> {r}"
            if link not in links:
                links.append(link)

    return SiteExplorationReport(
        base_url=target_url,
        ui_elements=elements,
        api_operations=ops,
        ui_to_api_links=links,
    )


def discover_target_profile(
    target_url: str,
    fallback_app: Any = None,
    timeout_s: float = 2.0,
) -> dict[str, Any]:
    """Read-only bootstrap discovery for health, OpenAPI, and auth login routes with partial-result diagnostics."""
    validate_target_url(target_url)
    base = target_url.rstrip("/")

    health_candidates = ["/health", "/healthz", "/api/health"]
    openapi_candidates = ["/openapi.json", "/api/docs/swagger.json", "/swagger.json"]
    auth_candidates = ["/api/auth/login", "/login", "/auth/token"]

    probe_results: list[dict[str, Any]] = []
    discovered_health: str | None = None
    discovered_openapi: str | None = None
    discovered_auth: list[str] = []

    def _probe(probe_type: str, path: str) -> tuple[str, int | None, str]:
        try:
            if fallback_app is not None:
                c = TestClient(fallback_app)
                resp = c.get(path)
            else:
                with httpx.Client(base_url=base, timeout=timeout_s) as c:
                    resp = c.get(path)
            code = resp.status_code
            if probe_type == "health" and code == 200:
                return ("discovered", code, "HTTP 200")
            if probe_type == "openapi" and code == 200:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and ("paths" in data or "openapi" in data or "swagger" in data):
                        return ("discovered", code, "Valid OpenAPI/Swagger schema")
                except ValueError:
                    return ("unknown", code, "Non-JSON response")
                return ("unknown", code, "JSON missing OpenAPI fields")
            if probe_type == "auth" and code in {200, 401, 405, 422}:
                return ("discovered", code, f"Auth route reachable (HTTP {code})")
            if code in {401, 403}:
                return ("blocked", code, f"Access blocked (HTTP {code})")
            return ("unknown", code, f"HTTP {code}")
        except httpx.TimeoutException as exc:
            return ("blocked", None, f"Timeout after {timeout_s}s: {exc}")
        except Exception as exc:  # noqa: BLE001
            return ("unknown", None, f"Probe error: {exc}")

    for p in health_candidates:
        st, code, detail = _probe("health", p)
        probe_results.append({"probe": "health", "path": p, "status": st, "http_status": code, "detail": detail})
        if st == "discovered" and discovered_health is None:
            discovered_health = p

    for p in openapi_candidates:
        st, code, detail = _probe("openapi", p)
        probe_results.append({"probe": "openapi", "path": p, "status": st, "http_status": code, "detail": detail})
        if st == "discovered" and discovered_openapi is None:
            discovered_openapi = f"{base}{p}"

    for p in auth_candidates:
        st, code, detail = _probe("auth", p)
        probe_results.append({"probe": "auth", "path": p, "status": st, "http_status": code, "detail": detail})
        if st == "discovered":
            discovered_auth.append(p)

    return {
        "target_url": base,
        "health_path": discovered_health or "/health",
        "health_discovered": discovered_health is not None,
        "openapi_url": discovered_openapi,
        "auth_routes": discovered_auth,
        "probe_results": probe_results,
    }
