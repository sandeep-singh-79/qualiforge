"use client";
import React, { useState } from "react";
import { JiraIssue, SprintInfo, TraceabilityData } from "../types";

export function V2RequirementsView({
  issues,
  sprints,
  traceability,
  ambiguityReport,
  onRefresh,
  onRerunAmbiguity,
  onUpdateStatus,
  onPostComment,
  onCreateStory,
  onVerifyInRunCenter,
  loading = false,
}: {
  issues: JiraIssue[];
  sprints: SprintInfo[];
  traceability: TraceabilityData;
  ambiguityReport?: {
    invest_score: number;
    testable_score: number;
    invest_breakdown?: Record<string, number>;
    proceed_recommended: boolean;
    items: Array<{ question: string }>;
  } | null;
  onRefresh: () => void;
  onRerunAmbiguity: (jiraKey: string) => void;
  onUpdateStatus: (jiraKey: string, status: "active" | "superseded" | "removed") => void;
  onPostComment: (jiraKey: string, comment?: string) => Promise<void> | void;
  onCreateStory: (story: { summary: string; description: string; acceptance_criteria: string[] }) => Promise<void> | void;
  onVerifyInRunCenter: (jiraKey: string) => void;
  loading?: boolean;
}) {
  const [selectedKey, setSelectedKey] = useState<string>(issues[0]?.key || "SHOP-101");
  const [sprintFilter, setSprintFilter] = useState<string>("all");
  const [assigneeFilter, setAssigneeFilter] = useState<string>("all");
  const [hideLocalStories, setHideLocalStories] = useState<boolean>(false);
  const [commentDraft, setCommentDraft] = useState<string>("");
  const [commentMsg, setCommentMsg] = useState<string>("");
  const [modal, setModal] = useState<"none" | "import" | "create">("none");
  const [newTitle, setNewTitle] = useState("");
  const [newTemplate, setNewTemplate] = useState("api-endpoint");

  const reqByKey = new Map((traceability.requirements || []).map((r) => [r.jira_key, r]));
  const assignees = Array.from(new Set(issues.map((i) => i.assignee || "Unassigned"))).sort();

  const filtered = issues.filter((i) => {
    const st = i.sprint_state || "unknown";
    if (sprintFilter === "active" && st !== "active") return false;
    else if (sprintFilter === "backlog" && st !== "backlog") return false;
    else if (sprintFilter === "unknown" && st !== "unknown") return false;
    else if (!["all", "active", "backlog", "unknown"].includes(sprintFilter) && i.sprint_id !== sprintFilter) return false;
    if (assigneeFilter !== "all" && (i.assignee || "Unassigned") !== assigneeFilter) return false;
    if (hideLocalStories && i.key.startsWith("LOCAL-")) return false;
    return true;
  });

  const activeIssue = filtered.find((i) => i.key === selectedKey) || filtered[0] || issues[0];
  const persisted = activeIssue ? reqByKey.get(activeIssue.key) : undefined;
  const acs = activeIssue?.acceptance_criteria || [];
  const breakdown = ambiguityReport?.invest_breakdown || {};

  const investRows = [
    { label: "Independent", ok: (breakdown.independent ?? 2) >= 1 },
    { label: "Negotiable", ok: (breakdown.negotiable ?? 2) >= 1 },
    { label: "Valuable", ok: (breakdown.valuable ?? 2) >= 1 },
    { label: "Estimable", ok: (breakdown.estimable ?? (acs.length > 0 ? 2 : 1)) >= 2 },
    { label: "Small", ok: (breakdown.small ?? 2) >= 1 },
    { label: "Testable", ok: (ambiguityReport?.testable_score ?? (acs.length > 0 ? 2 : 0)) >= 2 },
  ];

  async function handleComment() {
    if (!activeIssue) return;
    setCommentMsg("");
    await onPostComment(activeIssue.key, commentDraft);
    setCommentDraft("");
    setCommentMsg("Comment posted to Jira.");
  }

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Requirements &amp; Spec Health</h1>
          <div className="v2-muted">Sprint &amp; assignee triage, AC normalization, and inline INVEST readiness</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={() => setModal("import")}>
            Import from Jira
          </button>
          <button type="button" className="v2-btn primary" onClick={() => setModal("create")}>
            Create Story
          </button>
        </div>
      </div>

      <div className="v2-split">
        <div className="v2-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <h3 className="v2-section-title" style={{ margin: 0 }}>Story Backlog ({filtered.length})</h3>
            <button type="button" className="v2-btn sm" onClick={onRefresh} disabled={loading}>
              {loading ? "..." : "Refresh"}
            </button>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, marginBottom: 8 }}>
            <select aria-label="v2 Filter by Sprint" value={sprintFilter} onChange={(e) => setSprintFilter(e.target.value)} className="v2-input">
              <option value="all">All Sprints</option>
              <option value="active">Active Sprint</option>
              <option value="backlog">Backlog</option>
              <option value="unknown">Unmapped</option>
              {sprints.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <select aria-label="v2 Filter by Assignee" value={assigneeFilter} onChange={(e) => setAssigneeFilter(e.target.value)} className="v2-input">
              <option value="all">All Assignees</option>
              {assignees.map((a) => (
                <option key={a} value={a}>{a}</option>
              ))}
            </select>
          </div>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, marginBottom: 10, color: "var(--v2-muted)" }}>
            <input
              type="checkbox"
              checked={hideLocalStories}
              onChange={(e) => setHideLocalStories(e.target.checked)}
            />
            Hide LOCAL-* test stories
          </label>
          <ul className="v2-list">
            {filtered.map((iss) => {
              const p = reqByKey.get(iss.key);
              const hasGap = (iss.acceptance_criteria?.length || 0) === 0 || p?.status === "needs_po_clarification";
              const statusLabel = hasGap ? "spec gap" : (p?.status || iss.status || "active");
              const statusTone = hasGap ? "red" : (statusLabel === "active" || statusLabel === "ready_for_qa" ? "green" : statusLabel === "superseded" || statusLabel === "removed" ? "orange" : "blue");
              return (
                <li key={iss.key} style={{ padding: 0 }}>
                  <button
                    type="button"
                    onClick={() => setSelectedKey(iss.key)}
                    style={{
                      width: "100%",
                      textAlign: "left",
                      background: activeIssue?.key === iss.key ? "var(--v2-primary-soft)" : "transparent",
                      border: "none",
                      borderRadius: 8,
                      padding: "9px 8px",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 8,
                      cursor: "pointer",
                    }}
                  >
                    <span style={{ fontSize: 13 }}>
                      <strong>{iss.key}</strong> {iss.summary.slice(0, 28)}
                      <div className="v2-muted">{iss.sprint_name || "Backlog"} • {iss.assignee || "Unassigned"}</div>
                    </span>
                    <span className={`v2-status ${statusTone}`}>
                      {statusLabel}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="v2-card">
          {!activeIssue ? (
            <p className="v2-muted">No story selected.</p>
          ) : (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
                <h3 className="v2-section-title" style={{ margin: 0 }}>
                  Selected Story: {activeIssue.key}
                </h3>
                <div className="v2-actions">
                  <button type="button" className="v2-btn sm" onClick={() => onUpdateStatus(activeIssue.key, "superseded")}>Superseded</button>
                  <button type="button" className="v2-btn sm" onClick={() => onUpdateStatus(activeIssue.key, "removed")}>Removed</button>
                  <button type="button" className="v2-btn sm" onClick={() => onUpdateStatus(activeIssue.key, "active")}>Active</button>
                  <button type="button" className="v2-btn sm primary" onClick={() => onVerifyInRunCenter(activeIssue.key)}>
                    Verify in Run Center →
                  </button>
                </div>
              </div>
              <p className="v2-muted" style={{ marginTop: 0 }}>{activeIssue.description || activeIssue.summary}</p>
              <table className="v2-table">
                <thead>
                  <tr><th>Acceptance Criteria</th><th>Status</th></tr>
                </thead>
                <tbody>
                  {acs.length === 0 ? (
                    <tr><td>No structured ACs found</td><td><span className="v2-status red">missing</span></td></tr>
                  ) : (
                    acs.map((ac, idx) => (
                      <tr key={idx}>
                        <td>{ac}</td>
                        <td><span className="v2-status green">pass</span></td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>

              <div style={{ marginTop: 14, display: "flex", gap: 8 }}>
                <input
                  className="v2-input"
                  style={{ flex: 1 }}
                  placeholder="Post clarification comment to Jira..."
                  value={commentDraft}
                  onChange={(e) => setCommentDraft(e.target.value)}
                />
                <button type="button" className="v2-btn sm" onClick={() => void handleComment()}>
                  Post Comment
                </button>
              </div>
              {commentMsg && <div className="v2-muted" style={{ marginTop: 6, color: "var(--v2-success)" }}>{commentMsg}</div>}
            </>
          )}
        </div>

        <div className="v2-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <h3 className="v2-section-title" style={{ margin: 0 }}>INVEST &amp; Spec Checks</h3>
            {activeIssue && (
              <button type="button" className="v2-btn sm" onClick={() => onRerunAmbiguity(activeIssue.key)}>
                Re-run INVEST
              </button>
            )}
          </div>
          <div className="v2-muted" style={{ marginBottom: 8 }}>
            Score: <strong>{persisted?.invest_score ?? ambiguityReport?.invest_score ?? (acs.length > 0 ? 10 : 4)}/12</strong>
          </div>
          <ul className="v2-list">
            {investRows.map((row) => (
              <li key={row.label}>
                <span>{row.label}</span>
                <span className={`v2-status ${row.ok ? "green" : "red"}`}>
                  {row.ok ? "ok" : "needs review"}
                </span>
              </li>
            ))}
          </ul>
          {(ambiguityReport?.items?.length || 0) > 0 && (
            <div style={{ marginTop: 10 }}>
              <div className="v2-muted" style={{ fontWeight: 600 }}>PO Questions</div>
              <ul className="v2-list">
                {ambiguityReport?.items.slice(0, 3).map((q, i) => (
                  <li key={i} style={{ fontSize: 12 }}>{q.question}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>

      {modal !== "none" && (
        <div className="v2-modal-backdrop" role="dialog" aria-modal="true">
          <div className="v2-modal">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 className="v2-section-title" style={{ margin: 0 }}>
                {modal === "import" ? "Import from Jira & Sprint Mapping (17 / 46)" : "Create Story from Template (18 / 43)"}
              </h3>
              <button type="button" className="v2-btn sm" onClick={() => setModal("none")}>Close</button>
            </div>
            {modal === "import" ? (
              <>
                <p className="v2-muted">Synced {issues.length} Jira issues across {sprints.length} sprints. Missing sprint fields are preserved as <code>unknown</code>.</p>
                <button type="button" className="v2-btn primary" onClick={() => { onRefresh(); setModal("none"); }}>
                  Sync Latest from Jira
                </button>
              </>
            ) : (
              <div style={{ display: "grid", gap: 10 }}>
                <select className="v2-input" value={newTemplate} onChange={(e) => setNewTemplate(e.target.value)}>
                  <option value="api-endpoint">Template: REST API Endpoint + RBAC</option>
                  <option value="ui-checkout">Template: UI Checkout &amp; Promo Flow</option>
                </select>
                <input className="v2-input" placeholder="Story summary..." value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
                <button
                  type="button"
                  className="v2-btn primary"
                  disabled={!newTitle.trim()}
                  onClick={async () => {
                    const tplAc =
                      newTemplate === "api-endpoint"
                        ? "Authenticated caller receives HTTP 200; unauthorized caller receives HTTP 403."
                        : "Valid promo code reduces total by 20%; invalid code returns HTTP 422.";
                    await onCreateStory({
                      summary: newTitle.trim(),
                      description: `Template: ${newTemplate} — ${newTitle.trim()}`,
                      acceptance_criteria: [tplAc],
                    });
                    setNewTitle("");
                    setModal("none");
                  }}
                >
                  Save Draft to Backlog
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
