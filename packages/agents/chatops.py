"""ChatOps PR Comment Trigger Parser & Dispatcher (@qa-agent verify|heal|security|nfr)."""
from __future__ import annotations

import re
from typing import Any


CHATOPS_RE = re.compile(r"@qa-agent\s+(verify|heal|security|nfr)(?:\s+(.*))?$", re.IGNORECASE | re.MULTILINE)
TICKET_RE = re.compile(r"--ticket\s+([A-Z]+-\d+)", re.IGNORECASE)
ENV_RE = re.compile(r"--env\s+([a-zA-Z0-9_-]+)", re.IGNORECASE)


def parse_chatops_command(comment_body: str) -> dict[str, Any] | None:
    """Parse @qa-agent <action> [--ticket KEY] [--env NAME] from PR comment text."""
    match = CHATOPS_RE.search(comment_body or "")
    if not match:
        return None
    action = match.group(1).lower()
    rest = match.group(2) or ""
    t_match = TICKET_RE.search(rest)
    e_match = ENV_RE.search(rest)
    return {
        "action": action,
        "jira_key": t_match.group(1).upper() if t_match else "SHOP-101",
        "env_name": e_match.group(1) if e_match else "local-sandbox",
    }
