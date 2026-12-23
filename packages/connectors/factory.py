"""Connector factory: selects Live adapter when SecretStore/env creds exist, else Mock."""
from __future__ import annotations

from typing import Any
from packages.connectors.live_adapters import (
    LiveConfluenceAdapter,
    LiveGitHubAdapter,
    LiveGitLabAdapter,
    LiveJiraAdapter,
    LiveNotionAdapter,
    LiveReportPortalAdapter,
    LiveTestRailAdapter,
    LiveXrayAdapter,
)
from packages.connectors.mock_adapters import MockConfluenceAdapter, MockJiraAdapter, MockTestManagementAdapter
from packages.core.secrets import SecretStore


def build_connectors(secrets: SecretStore, engine: Any | None = None) -> tuple[object, object, object]:
    jira_creds = secrets.get_integration_creds("jira")
    jira = (
        LiveJiraAdapter(jira_creds["base_url"], jira_creds["username"], jira_creds["token"], engine=engine)
        if jira_creds and jira_creds.get("base_url") and jira_creds.get("token")
        else MockJiraAdapter()
    )

    conf_creds = secrets.get_integration_creds("confluence")
    conf = (
        LiveConfluenceAdapter(conf_creds["base_url"], conf_creds["username"], conf_creds["token"])
        if conf_creds and conf_creds.get("base_url") and conf_creds.get("token")
        else MockConfluenceAdapter()
    )

    tr_creds = secrets.get_integration_creds("testrail")
    tm = (
        LiveTestRailAdapter(tr_creds["base_url"], tr_creds["username"], tr_creds["token"], engine=engine)
        if tr_creds and tr_creds.get("base_url") and tr_creds.get("token")
        else MockTestManagementAdapter()
    )
    return jira, conf, tm


def build_extended_connectors(secrets: SecretStore) -> dict[str, Any]:
    """Instantiate optional Wave-3 live connectors when credentials are configured."""
    out: dict[str, Any] = {}
    gh = secrets.get_integration_creds("github")
    if gh and gh.get("token"):
        out["github"] = LiveGitHubAdapter(gh["token"], gh.get("username") or gh.get("base_url") or "")
    gl = secrets.get_integration_creds("gitlab")
    if gl and gl.get("base_url") and gl.get("token"):
        out["gitlab"] = LiveGitLabAdapter(gl["base_url"], gl["token"], gl.get("username") or "1")
    notion = secrets.get_integration_creds("notion")
    if notion and notion.get("token"):
        out["notion"] = LiveNotionAdapter(notion["token"])
    xray = secrets.get_integration_creds("xray")
    if xray and xray.get("base_url") and xray.get("token"):
        out["xray"] = LiveXrayAdapter(xray["base_url"], xray["token"])
    rp = secrets.get_integration_creds("reportportal")
    if rp and rp.get("base_url") and rp.get("token"):
        out["reportportal"] = LiveReportPortalAdapter(rp["base_url"], rp["token"], rp.get("username") or "default_personal")
    return out
