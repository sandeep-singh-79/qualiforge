"""Live REST adapters for Jira v3, Confluence v2, TestRail, and GitHub PRs."""
from __future__ import annotations

import httpx
from sqlalchemy.engine import Engine

from packages.core.contracts import DefectDraft, RiskTestPlan, TestProposal
from packages.core.outbox import get_connector_external_id, save_connector_external_id


def _extract_adf_text(node: object) -> str:
    """Recursively extract plain text from Jira ADF doc/list/paragraph or string."""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "\n".join(part for part in (_extract_adf_text(n) for n in node) if part)
    if isinstance(node, dict):
        if "text" in node and isinstance(node["text"], str):
            return node["text"]
        if "content" in node:
            sep = "\n" if node.get("type") in {"doc", "paragraph", "bulletList", "orderedList", "listItem"} else " "
            return sep.join(part for part in (_extract_adf_text(c) for c in node["content"]) if part)
    return ""


def _extract_acceptance_criteria(desc_text: str) -> list[str]:
    acs: list[str] = []
    for raw_line in desc_text.splitlines():
        line = raw_line.strip()
        if line.startswith(("- ", "* ", "• ")):
            acs.append(line[2:].strip())
    return acs


def _normalize_jira_issue(
    data: dict,
    fallback_project: str = "",
    sprint_field_id: str | None = None,
) -> dict:
    fields = data.get("fields", {})
    desc_text = _extract_adf_text(fields.get("description", "")).strip()
    raw_comments = (fields.get("comment") or {}).get("comments", []) if isinstance(fields.get("comment"), dict) else []
    comments = [
        {"id": str(c.get("id", "")), "body": _extract_adf_text(c.get("body", "")).strip()}
        for c in raw_comments
        if isinstance(c, dict)
    ]
    assignee_obj = fields.get("assignee")
    assignee = (assignee_obj.get("displayName") if isinstance(assignee_obj, dict) else None) or "Unassigned"

    sprint_id: str | None = None
    sprint_name: str = "Unmapped"
    sprint_state: str = "unknown"
    sprint_mapping_note: str | None = None

    candidate_key = "sprint" if "sprint" in fields else (sprint_field_id if sprint_field_id and sprint_field_id in fields else ("customfield_10020" if "customfield_10020" in fields else None))
    if candidate_key is not None:
        raw_sprint = fields.get(candidate_key)
        sprint_list = [raw_sprint] if isinstance(raw_sprint, dict) else (raw_sprint if isinstance(raw_sprint, list) else [])
        sprint_dicts = [s for s in sprint_list if isinstance(s, dict)]
        if sprint_dicts:
            chosen = next((s for s in sprint_dicts if str(s.get("state", "")).lower() == "active"), sprint_dicts[-1])
            sprint_id = str(chosen.get("id")) if chosen.get("id") is not None else None
            sprint_name = str(chosen.get("name") or sprint_id or "Active Sprint")
            sprint_state = str(chosen.get("state") or "active").lower()
        elif raw_sprint == [] or (raw_sprint is None and sprint_field_id is not None):
            sprint_name = "Backlog"
            sprint_state = "backlog"
        else:
            sprint_mapping_note = "Sprint metadata unavailable or unmapped in Jira response."
    else:
        sprint_mapping_note = "Sprint field not present in Jira field schema; preserved as unknown."

    return {
        "key": data["key"],
        "project": fields.get("project", {}).get("key", fallback_project),
        "status": fields.get("status", {}).get("name", ""),
        "summary": fields.get("summary", ""),
        "description": desc_text,
        "acceptance_criteria": _extract_acceptance_criteria(desc_text),
        "comments": comments,
        "assignee": assignee,
        "sprint_id": sprint_id,
        "sprint_name": sprint_name,
        "sprint_state": sprint_state,
        "sprint_mapping_note": sprint_mapping_note,
    }


class LiveJiraAdapter:
    def __init__(self, base_url: str, email: str, api_token: str, engine: Engine | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.auth = (email, api_token)
        self.engine = engine
        self._idempotency_map: dict[str, str] = {}
        self._sprint_field_id: str | None = None
        self._sprint_field_discovered: bool = False

    async def _discover_sprint_field_id(self) -> str | None:
        if self._sprint_field_discovered:
            return self._sprint_field_id
        self._sprint_field_discovered = True
        try:
            async with httpx.AsyncClient(timeout=10.0, auth=self.auth) as client:
                res = await client.get(f"{self.base_url}/rest/api/3/field")
                if res.status_code == 200:
                    for fld in res.json():
                        if not isinstance(fld, dict):
                            continue
                        schema_custom = (fld.get("schema") or {}).get("custom", "")
                        name = str(fld.get("name", "")).strip().lower()
                        if "gh-sprint" in str(schema_custom) or name == "sprint":
                            self._sprint_field_id = str(fld.get("id"))
                            break
        except Exception:  # noqa: BLE001
            self._sprint_field_id = None
        return self._sprint_field_id

    def _lookup_idempotency(self, key: str) -> str | None:
        if key in self._idempotency_map:
            return self._idempotency_map[key]
        if self.engine is not None:
            ext = get_connector_external_id(self.engine, "jira", key)
            if ext is not None:
                self._idempotency_map[key] = ext
                return ext
        return None

    def _record_idempotency(self, key: str, ext_id: str) -> None:
        self._idempotency_map[key] = ext_id
        if self.engine is not None:
            save_connector_external_id(self.engine, "jira", key, ext_id)

    async def get_issue(self, key: str) -> dict:
        sprint_fld = await self._discover_sprint_field_id()
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.get(f"{self.base_url}/rest/api/3/issue/{key}")
            res.raise_for_status()
            data = res.json()
        return _normalize_jira_issue(data, sprint_field_id=sprint_fld)

    async def list_issues(self, project_key: str | None = None) -> list[dict]:
        sprint_fld = await self._discover_sprint_field_id()
        fields_param = "summary,description,status,project,comment,assignee,sprint"
        if sprint_fld:
            fields_param += f",{sprint_fld}"
        elif "customfield_10020" not in fields_param:
            fields_param += ",customfield_10020"
        jql = f'project = "{project_key}" ORDER BY updated DESC' if project_key else "ORDER BY updated DESC"

        all_issues: list[dict] = []
        next_page_token: str | None = None
        start_at = 0
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            for _ in range(20):
                params: dict[str, Any] = {"jql": jql, "maxResults": 100, "fields": fields_param}
                if next_page_token:
                    params["nextPageToken"] = next_page_token
                elif start_at > 0:
                    params["startAt"] = start_at
                res = await client.get(f"{self.base_url}/rest/api/3/search/jql", params=params)
                res.raise_for_status()
                body = res.json()
                page_issues = body.get("issues", [])
                all_issues.extend(page_issues)

                token = body.get("nextPageToken")
                is_last = body.get("isLast")
                if token:
                    next_page_token = str(token)
                    continue
                total = body.get("total")
                if isinstance(total, int) and len(all_issues) < total and page_issues:
                    start_at += len(page_issues)
                    continue
                if is_last is False and page_issues:
                    start_at += len(page_issues)
                    continue
                break

        return [_normalize_jira_issue(i, fallback_project=project_key or "", sprint_field_id=sprint_fld) for i in all_issues]

    async def list_sprints(self) -> list[dict]:
        issues = await self.list_issues()
        seen: dict[str, dict] = {}
        for iss in issues:
            sid = iss.get("sprint_id")
            if sid and sid not in seen:
                seen[sid] = {
                    "id": sid,
                    "name": iss.get("sprint_name") or sid,
                    "state": iss.get("sprint_state") or "active",
                }
        return list(seen.values())

    async def list_delivered_issues(self, project_key: str) -> list[dict]:
        jql = f'project = "{project_key}" AND statusCategory = Done ORDER BY updated DESC'
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.get(f"{self.base_url}/rest/api/3/search/jql", params={"jql": jql, "maxResults": 10})
            res.raise_for_status()
            issues = res.json().get("issues", [])
        return [
            {"key": i["key"], "project": project_key, "status": "Done", "summary": i.get("fields", {}).get("summary", "")}
            for i in issues
        ]

    async def post_comment(self, key: str, body: str, idempotency_key: str) -> str:
        cached = self._lookup_idempotency(idempotency_key)
        if cached is not None:
            return cached
        adf_body = {
            "body": {
                "type": "doc",
                "version": 1,
                "content": [{"type": "paragraph", "content": [{"type": "text", "text": body}]}],
            }
        }
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.post(f"{self.base_url}/rest/api/3/issue/{key}/comment", json=adf_body)
            res.raise_for_status()
            cmt_id = str(res.json().get("id", ""))
        self._record_idempotency(idempotency_key, cmt_id)
        return cmt_id

    async def create_defect(self, draft: DefectDraft) -> str:
        cached = self._lookup_idempotency(draft.idempotency_key)
        if cached is not None:
            return cached
        payload = {
            "fields": {
                "summary": draft.summary,
                "issuetype": {"name": "Bug"},
                "description": {
                    "type": "doc",
                    "version": 1,
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [{"type": "text", "text": f"Expected: {draft.expected_behavior}\nActual: {draft.actual_behavior}"}],
                        }
                    ],
                },
            }
        }
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.post(f"{self.base_url}/rest/api/3/issue", json=payload)
            res.raise_for_status()
            bug_key = str(res.json().get("key", ""))
        self._record_idempotency(draft.idempotency_key, bug_key)
        return bug_key


class LiveConfluenceAdapter:
    def __init__(self, base_url: str, email: str, api_token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.auth = (email, api_token)

    async def get_page(self, page_id: str) -> dict:
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.get(f"{self.base_url}/wiki/api/v2/pages/{page_id}", params={"body-format": "storage"})
            res.raise_for_status()
            data = res.json()
        return {
            "id": data["id"],
            "title": data.get("title", ""),
            "body": data.get("body", {}).get("storage", {}).get("value", ""),
            "version": data.get("version", {}).get("number", 1),
        }

    async def publish_page(self, space_id: str, title: str, html_body: str) -> str:
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.post(
                f"{self.base_url}/wiki/api/v2/pages",
                json={"spaceId": space_id, "status": "current", "title": title, "body": {"representation": "storage", "value": html_body}},
            )
            res.raise_for_status()
            return str(res.json().get("id", ""))


class LiveNotionAdapter:
    def __init__(self, api_token: str) -> None:
        self.headers = {"Authorization": f"Bearer {api_token}", "Notion-Version": "2022-06-28"}

    async def publish_page(self, parent_page_id: str, title: str, markdown_body: str) -> str:
        payload = {
            "parent": {"page_id": parent_page_id},
            "properties": {"title": {"title": [{"text": {"content": title}}]}},
            "children": [{"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": markdown_body[:1900]}}]}}],
        }
        async with httpx.AsyncClient(timeout=15.0, headers=self.headers) as client:
            res = await client.post("https://api.notion.com/v1/pages", json=payload)
            res.raise_for_status()
            return str(res.json().get("id", ""))


class LiveTestRailAdapter:
    def __init__(self, base_url: str, email: str, api_key: str, engine: Engine | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.auth = (email, api_key)
        self.engine = engine
        self._idempotency_map: dict[str, str] = {}

    def _lookup_idempotency(self, key: str) -> str | None:
        if key in self._idempotency_map:
            return self._idempotency_map[key]
        if self.engine is not None:
            ext = get_connector_external_id(self.engine, "testrail", key)
            if ext is not None:
                self._idempotency_map[key] = ext
                return ext
        return None

    def _record_idempotency(self, key: str, ext_id: str) -> None:
        self._idempotency_map[key] = ext_id
        if self.engine is not None:
            save_connector_external_id(self.engine, "testrail", key, ext_id)

    async def list_cases(self, project_key: str) -> list[dict]:
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.get(f"{self.base_url}/index.php?/api/v2/get_cases/{project_key}")
            res.raise_for_status()
            return res.json().get("cases", [])

    async def upsert_case(self, proposal: TestProposal, idempotency_key: str) -> str:
        cached = self._lookup_idempotency(idempotency_key)
        if cached is not None:
            return cached
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.post(
                f"{self.base_url}/index.php?/api/v2/add_case/1",
                json={"title": proposal.title, "custom_ac_id": proposal.ac_id},
            )
            res.raise_for_status()
            case_id = str(res.json().get("id", ""))
        self._record_idempotency(idempotency_key, case_id)
        return case_id

    async def upsert_test_plan(self, plan: RiskTestPlan, idempotency_key: str) -> str:
        cached = self._lookup_idempotency(idempotency_key)
        if cached is not None:
            return cached
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.post(
                f"{self.base_url}/index.php?/api/v2/add_plan/1",
                json={"name": f"Risk Plan {plan.jira_key} ({plan.plan_id})"},
            )
            res.raise_for_status()
            ext_id = str(res.json().get("id", ""))
        self._record_idempotency(idempotency_key, ext_id)
        return ext_id

    async def sync_execution_run(self, external_plan_id: str, results: list[dict]) -> str:
        async with httpx.AsyncClient(timeout=15.0, auth=self.auth) as client:
            res = await client.post(
                f"{self.base_url}/index.php?/api/v2/add_results/{external_plan_id}",
                json={"results": results},
            )
            res.raise_for_status()
            return str(res.json().get("id", "synced"))


class LiveGitHubAdapter:
    def __init__(self, token: str, repo: str) -> None:
        self.token = token
        self.repo = repo

    async def post_pr_comment(self, pr_number: int, body: str) -> str:
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json"}
        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            res = await client.post(
                f"https://api.github.com/repos/{self.repo}/issues/{pr_number}/comments",
                json={"body": body},
            )
            res.raise_for_status()
            return str(res.json().get("id", ""))

    async def list_pr_changed_files(self, pr_number: int) -> list[str]:
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json"}
        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            res = await client.get(f"https://api.github.com/repos/{self.repo}/pulls/{pr_number}/files")
            res.raise_for_status()
            return [str(f["filename"]) for f in res.json() if isinstance(f, dict) and "filename" in f]


class LiveGitLabAdapter:
    def __init__(self, base_url: str, token: str, project_id: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"PRIVATE-TOKEN": token}
        self.project_id = project_id

    async def post_mr_comment(self, mr_iid: int, body: str) -> str:
        async with httpx.AsyncClient(timeout=15.0, headers=self.headers) as client:
            res = await client.post(
                f"{self.base_url}/api/v4/projects/{self.project_id}/merge_requests/{mr_iid}/notes",
                json={"body": body},
            )
            res.raise_for_status()
            return str(res.json().get("id", ""))


class LiveXrayAdapter:
    def __init__(self, base_url: str, bearer_token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {bearer_token}"}

    async def import_execution_results(self, test_execution_key: str, tests: list[dict]) -> str:
        async with httpx.AsyncClient(timeout=15.0, headers=self.headers) as client:
            res = await client.post(
                f"{self.base_url}/api/v2/import/execution",
                json={"testExecutionKey": test_execution_key, "tests": tests},
            )
            res.raise_for_status()
            return str(res.json().get("key", test_execution_key))


class LiveReportPortalAdapter:
    def __init__(self, base_url: str, api_token: str, project: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {api_token}"}
        self.project = project

    async def start_launch(self, name: str, start_time_ms: int) -> str:
        async with httpx.AsyncClient(timeout=15.0, headers=self.headers) as client:
            res = await client.post(
                f"{self.base_url}/api/v1/{self.project}/launch",
                json={"name": name, "startTime": start_time_ms, "mode": "DEFAULT"},
            )
            res.raise_for_status()
            return str(res.json().get("id", ""))
