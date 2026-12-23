"""Compile scrubbed HAR external origins into deterministic Playwright page.route() stubs."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse


def generate_playwright_route_stubs(scrubbed_har_path: Path, sut_base_url: str) -> str:
    """Emit TypeScript Playwright page.route() stubs for non-SUT external origins."""
    entries = json.loads(scrubbed_har_path.read_text(encoding="utf-8"))
    sut_host = (urlparse(sut_base_url).hostname or "").lower()
    stubs: list[str] = ["// Auto-generated deterministic network stubs from scrubbed HAR"]
    seen_urls: set[str] = set()

    for entry in entries:
        url = str(entry.get("url", ""))
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not host or host == sut_host or url in seen_urls:
            continue
        seen_urls.add(url)
        status = int(entry.get("status", 200))
        body = json.dumps(entry.get("response_body", {"stubbed": True}))
        stubs.append(
            f"await page.route('{url}', async (route) => {{\n"
            f"  await route.fulfill({{ status: {status}, contentType: 'application/json', body: JSON.stringify({body}) }});\n"
            f"}});"
        )

    return "\n\n".join(stubs)
