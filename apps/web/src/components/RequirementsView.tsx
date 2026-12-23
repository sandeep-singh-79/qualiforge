"use client";
import React, { useState } from "react";
import { JiraIssue, TraceabilityData, cardStyle, inputStyle } from "./types";

export function RequirementsView({
  issues,
  traceability,
  jiraBaseUrl,
  onVerifyInWizard,
  onRerunAmbiguity,
  onUpdateStatus,
  onPostComment,
  onRefresh,
  loading = false,
  errorMsg,
}: {
  issues: JiraIssue[];
  traceability: TraceabilityData;
  jiraBaseUrl?: string;
  onVerifyInWizard: (jiraKey: string) => void;
  onRerunAmbiguity: (jiraKey: string) => void;
  onUpdateStatus: (jiraKey: string, status: "superseded" | "removed" | "active") => void;
  onPostComment: (jiraKey: string, comment?: string) => Promise<void> | void;
  onRefresh: () => void;
  loading?: boolean;
  errorMsg?: string;
}) {
  const [selectedKey, setSelectedKey] = useState<string>(issues[0]?.key || "SHOP-101");
  const [sprintFilter, setSprintFilter] = useState<string>("all");
  const [assigneeFilter, setAssigneeFilter] = useState<string>("all");
  const [commentDraft, setCommentDraft] = useState<string>("");
  const [commentStatus, setCommentStatus] = useState<string>("");
  const [commentError, setCommentError] = useState<string>("");
  const reqByKey = new Map((traceability.requirements || []).map((r) => [r.jira_key, r]));

  const sprintOptions = Array.from(
    new Map(
      issues
        .filter((i) => i.sprint_id && i.sprint_name)
        .map((i) => [i.sprint_id as string, { id: i.sprint_id as string, name: i.sprint_name as string, state: i.sprint_state || "" }])
    ).values()
  );
  const assigneeOptions = Array.from(new Set(issues.map((i) => i.assignee || "Unassigned"))).sort();

  const filteredIssues = issues.filter((i) => {
    const spState = i.sprint_state || "unknown";
    if (sprintFilter === "active" && spState !== "active") return false;
    else if (sprintFilter === "backlog" && spState !== "backlog") return false;
    else if (sprintFilter === "unknown" && spState !== "unknown") return false;
    else if (!["all", "active", "backlog", "unknown"].includes(sprintFilter) && i.sprint_id !== sprintFilter) return false;

    const assignee = i.assignee || "Unassigned";
    if (assigneeFilter !== "all" && assignee !== assigneeFilter) return false;
    return true;
  });

  const activeIssue = filteredIssues.find((i) => i.key === selectedKey) || filteredIssues[0] || issues.find((i) => i.key === selectedKey) || issues[0];
  const activePersisted = activeIssue ? reqByKey.get(activeIssue.key) : undefined;
  const linkedTests = (traceability.tests || []).filter((t) =>
    activeIssue ? t.title.toUpperCase().includes(activeIssue.key.toUpperCase()) : false
  );

  return (
    <>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Requirements &amp; Story Intake</h1>
          <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: 14 }}>
            Acceptance Criteria normalization, INVEST readiness, lifecycle status, and AC → test coverage preview
          </p>
        </div>
        <button
          onClick={onRefresh}
          disabled={loading}
          aria-busy={loading}
          style={{ padding: "8px 14px", borderRadius: 8, background: "#1e293b", color: "var(--text-primary)", border: "1px solid #334155", fontWeight: 600 }}
        >
          {loading ? "Refreshing..." : "Refresh Stories"}
        </button>
      </header>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px" }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {errorMsg}</span>
        </div>
      )}

      <div className="grid-two">
        <section style={cardStyle}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
            <h2 style={{ margin: 0, fontSize: 17 }}>Stories ({filteredIssues.length}/{issues.length})</h2>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <select aria-label="Filter by Sprint" value={sprintFilter} onChange={(e) => setSprintFilter(e.target.value)} style={{ ...inputStyle, padding: "6px 10px", fontSize: 12 }}>
                <option value="all">All Sprints</option>
                <option value="active">Active Sprint</option>
                <option value="backlog">Backlog</option>
                <option value="unknown">Unmapped</option>
                {sprintOptions.map((sp) => (
                  <option key={sp.id} value={sp.id}>{sp.name} ({sp.state})</option>
                ))}
              </select>
              <select aria-label="Filter by Assignee" value={assigneeFilter} onChange={(e) => setAssigneeFilter(e.target.value)} style={{ ...inputStyle, padding: "6px 10px", fontSize: 12 }}>
                <option value="all">All Assignees</option>
                {assigneeOptions.map((a) => (
                  <option key={a} value={a}>{a}</option>
                ))}
              </select>
            </div>
          </div>
          {filteredIssues.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>No stories match the selected sprint/assignee filters.</p>
          ) : (
            <div style={{ display: "grid", gap: 8 }}>
              {filteredIssues.map((issue) => {
                const persisted = reqByKey.get(issue.key);
                const isSelected = activeIssue?.key === issue.key;
                const spLabel = issue.sprint_name || (issue.sprint_state === "backlog" ? "Backlog" : "Unmapped");
                const assigneeLabel = issue.assignee || "Unassigned";
                return (
                  <button
                    key={issue.key}
                    onClick={() => setSelectedKey(issue.key)}
                    style={{
                      textAlign: "left",
                      padding: 12,
                      borderRadius: 8,
                      border: isSelected ? "1px solid #38bdf8" : "1px solid #1e293b",
                      background: isSelected ? "#0f172a" : "#0b1020",
                      color: "var(--text-primary)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                      <strong>{issue.key}: {issue.summary}</strong>
                      <span style={{ fontSize: 12, color: persisted ? "var(--status-ok)" : "var(--text-muted)" }}>
                        {persisted ? `INVEST ${persisted.invest_score}/12 • ${persisted.status}` : issue.status}
                      </span>
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", fontSize: 11, color: "var(--text-muted)", marginTop: 6 }}>
                      <span>ACs: {issue.acceptance_criteria?.length || 0}</span>
                      <span style={{ padding: "1px 6px", borderRadius: 4, background: "#1e293b", color: "#93c5fd" }}>{spLabel}</span>
                      <span style={{ padding: "1px 6px", borderRadius: 4, background: "#1e293b", color: assigneeLabel === "Unassigned" ? "#fcd34d" : "#cbd5e1" }}>{assigneeLabel}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        <section style={cardStyle}>
          {!activeIssue ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>Select a story to inspect ACs and coverage.</p>
          ) : (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <h2 style={{ margin: 0, fontSize: 17 }}>{activeIssue.key}</h2>
                  {jiraBaseUrl && (
                    <a
                      href={`${jiraBaseUrl.replace(/\/+$/, "")}/browse/${activeIssue.key}`}
                      target="_blank"
                      rel="noreferrer"
                      style={{ fontSize: 12, color: "#38bdf8", textDecoration: "none" }}
                    >
                      Open in Jira ↗
                    </a>
                  )}
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button
                    onClick={() => onRerunAmbiguity(activeIssue.key)}
                    style={{ padding: "6px 10px", borderRadius: 8, background: "#1e293b", color: "#e2e8f0", border: "1px solid #334155", fontSize: 12 }}
                  >
                    Re-run Ambiguity
                  </button>
                  <button
                    onClick={() => onUpdateStatus(activeIssue.key, "superseded")}
                    style={{ padding: "6px 10px", borderRadius: 8, background: "#422006", color: "#fde68a", border: "1px solid #92400e", fontSize: 12 }}
                  >
                    Mark Superseded
                  </button>
                  <button
                    onClick={() => onUpdateStatus(activeIssue.key, "removed")}
                    style={{ padding: "6px 10px", borderRadius: 8, background: "#3b0a0a", color: "#fecaca", border: "1px solid #7f1d1d", fontSize: 12 }}
                  >
                    Mark Removed
                  </button>
                  <button
                    onClick={() => onVerifyInWizard(activeIssue.key)}
                    style={{ padding: "6px 12px", borderRadius: 8, background: "#22c55e", color: "#052e16", fontWeight: 700, border: "none", fontSize: 12 }}
                  >
                    Verify in Wizard →
                  </button>
                </div>
              </div>
              <p style={{ margin: "0 0 12px", fontSize: 13, color: "#cbd5e1" }}>
                {activeIssue.description || "No description provided."}
              </p>
              <h3 style={{ margin: "0 0 6px", fontSize: 14, color: "var(--text-muted)" }}>
                Acceptance Criteria ({activeIssue.acceptance_criteria?.length || 0})
              </h3>
              {activeIssue.acceptance_criteria && activeIssue.acceptance_criteria.length > 0 ? (
                <ul style={{ margin: "0 0 14px", paddingLeft: 18, fontSize: 13, color: "#e2e8f0" }}>
                  {activeIssue.acceptance_criteria.map((ac, idx) => (
                    <li key={idx} style={{ marginBottom: 4 }}>{ac}</li>
                  ))}
                </ul>
              ) : (
                <p style={{ color: "var(--status-err)", fontSize: 13 }}>! No acceptance criteria defined (will fail INVEST Testable gate).</p>
              )}

              <div style={{ margin: "12px 0 16px", padding: 10, borderRadius: 8, background: "#0b1020", border: "1px solid #1e293b" }}>
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 6 }}>
                  Jira Clarification Feedback (edit ACs in Jira, then click Refresh Stories)
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <input
                    aria-label="Jira comment draft"
                    value={commentDraft}
                    onChange={(e) => setCommentDraft(e.target.value)}
                    placeholder="Optional custom comment (leave blank to auto-send INVEST questions)"
                    style={{ flex: 1, minWidth: 220, padding: "7px 10px", borderRadius: 6, background: "#131a2e", border: "1px solid #334155", color: "#e2e8f0", fontSize: 12 }}
                  />
                  <button
                    onClick={async () => {
                      setCommentError("");
                      setCommentStatus("");
                      try {
                        await onPostComment(activeIssue.key, commentDraft || undefined);
                        setCommentDraft("");
                        setCommentStatus(`✓ Posted clarifying comment to ${activeIssue.key}`);
                      } catch (err) {
                        setCommentError(err instanceof Error ? err.message : `Failed to post comment to ${activeIssue.key}`);
                      }
                    }}
                    style={{ padding: "7px 12px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none", fontSize: 12, fontWeight: 600 }}
                  >
                    Post Comment to Jira
                  </button>
                </div>
                {commentError && <div role="alert" style={{ marginTop: 6, fontSize: 12, color: "#fca5a5" }}>✕ {commentError}</div>}
                {commentStatus && <div role="status" style={{ marginTop: 6, fontSize: 12, color: "#4ade80" }}>{commentStatus}</div>}
              </div>

              <h3 style={{ margin: "0 0 6px", fontSize: 14, color: "var(--text-muted)" }}>
                Linked Test Coverage Preview ({linkedTests.length})
              </h3>
              {linkedTests.length === 0 ? (
                <p style={{ fontSize: 12, color: "var(--text-muted)", margin: 0 }}>
                  No persisted tests linked yet. Click <strong>Verify in Wizard</strong> to generate &amp; verify.
                </p>
              ) : (
                <div style={{ display: "grid", gap: 6 }}>
                  {linkedTests.slice(0, 6).map((t) => (
                    <div key={t.id} style={{ padding: "6px 10px", background: "#0b1020", border: "1px solid #1e293b", borderRadius: 6, fontSize: 12, display: "flex", justifyContent: "space-between", gap: 8 }}>
                      <span>[{t.test_type.toUpperCase()}] {t.title}</span>
                      <span style={{ color: "var(--accent-cyan)" }}>{t.status}</span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}
