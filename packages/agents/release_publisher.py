"""Release Readiness Publishing Integrations (Confluence / Slack / Microsoft Teams)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx


def build_release_briefing(report: Any) -> dict[str, Any]:
    """Format ReleaseReadinessReport into Markdown (Confluence), Slack Block Kit, and Teams Card payloads."""
    blockers = list(getattr(report, "blockers", []) or [])
    waivers = list(getattr(report, "waivers_applied", []) or [])
    md = "\n".join(
        [
            f"# Release Readiness Briefing — {report.release_version}",
            f"- **Decision:** `{report.decision}`",
            f"- **P0 Coverage:** {report.p0_coverage_pct:.1f}% | **P0 Pass Rate:** {report.p0_pass_rate:.1f}%",
            f"- **Open Defects:** P0={report.open_p0_defects}, P1={report.open_p1_defects}",
            f"- **Blockers:** {', '.join(blockers) or 'None'}",
            f"- **Waivers Applied:** {len(waivers)}",
        ]
    )
    slack_payload = {
        "text": f"Release {report.release_version}: {report.decision} (P0 Pass Rate {report.p0_pass_rate:.1f}%)",
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": f"Release {report.release_version} — {report.decision}"}},
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"*P0 Coverage:* {report.p0_coverage_pct:.1f}% | *P0 Pass Rate:* {report.p0_pass_rate:.1f}%\n"
                        f"*Open P0/P1:* {report.open_p0_defects}/{report.open_p1_defects} | *Blockers:* {len(blockers)}"
                    ),
                },
            },
        ],
    }
    teams_payload = {
        "@type": "MessageCard",
        "summary": f"Release {report.release_version}: {report.decision}",
        "title": f"Release {report.release_version} — {report.decision}",
        "text": f"P0 Coverage {report.p0_coverage_pct:.1f}%, P0 Pass Rate {report.p0_pass_rate:.1f}%, Blockers: {', '.join(blockers) or 'None'}",
    }
    return {"markdown": md, "slack": slack_payload, "teams": teams_payload}


async def publish_release_briefing(
    report: Any,
    channels: list[str],
    webhook_urls: dict[str, str] | None = None,
    artifact_dir: Path | None = None,
) -> dict[str, Any]:
    """Publish release briefing to requested channels (live webhook if configured, else staged artifact)."""
    briefings = build_release_briefing(report)
    out_dir = artifact_dir or Path("artifacts") / "release_briefings"
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / f"release_{report.release_version}.md"
    md_path.write_text(briefings["markdown"], encoding="utf-8")

    urls = webhook_urls or {}
    results: list[dict[str, Any]] = []
    for ch in channels:
        channel = ch.strip().lower()
        if channel not in {"confluence", "slack", "teams"}:
            results.append({"channel": channel, "status": "unsupported"})
            continue
        url = urls.get(channel)
        if url and url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            payload = (
                {"title": f"Release {report.release_version}", "body": briefings["markdown"]}
                if channel == "confluence"
                else briefings[channel]
            )
            try:
                async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                    resp = await client.post(url, json=payload)
                results.append({"channel": channel, "status": "published" if resp.status_code < 400 else "failed", "status_code": resp.status_code})
            except httpx.HTTPError as exc:
                results.append({"channel": channel, "status": "failed", "error": str(exc)})
        else:
            staged = out_dir / f"release_{report.release_version}_{channel}.json"
            staged.write_text(
                json.dumps(briefings["slack"] if channel == "slack" else briefings["teams"] if channel == "teams" else {"markdown": briefings["markdown"]}, indent=2),
                encoding="utf-8",
            )
            results.append({"channel": channel, "status": "staged_artifact", "artifact_path": str(staged)})

    return {"release_version": report.release_version, "decision": report.decision, "markdown_path": str(md_path), "channels": results}
