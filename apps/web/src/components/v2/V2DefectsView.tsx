"use client";
import React, { useMemo, useState } from "react";
import { DefectDraftItem, DefectLoggedItem, DefectQueueItem, JiraIssue } from "../types";

type DraftForm = {
  id?: string;
  jira_key: string;
  summary: string;
  description: string;
  expected_behavior: string;
  actual_behavior: string;
  evidence_paths: string;
  classification: string;
};

function toFormValue(storyKey: string): DraftForm {
  return {
    jira_key: storyKey,
    summary: "",
    description: "",
    expected_behavior: "",
    actual_behavior: "",
    evidence_paths: "",
    classification: "product_bug",
  };
}

export function V2DefectsView({
  issues,
  drafts,
  logged,
  queued,
  loading,
  statusMsg,
  warningMsg,
  onRefresh,
  onSaveDraft,
  onLogDraft,
}: {
  issues: JiraIssue[];
  drafts: DefectDraftItem[];
  logged: DefectLoggedItem[];
  queued: DefectQueueItem[];
  loading: boolean;
  statusMsg: string;
  warningMsg: string;
  onRefresh: () => void;
  onSaveDraft: (draft: DraftForm) => Promise<void>;
  onLogDraft: (id: string) => Promise<void>;
}) {
  const [storyFilter, setStoryFilter] = useState<string>("all");
  const [form, setForm] = useState<DraftForm>(toFormValue(issues[0]?.key || ""));
  const [saving, setSaving] = useState(false);

  const visibleDrafts = useMemo(
    () => drafts.filter((d) => storyFilter === "all" || d.jira_key === storyFilter),
    [drafts, storyFilter]
  );
  const visibleLogged = useMemo(
    () => logged.filter((d) => storyFilter === "all" || d.jira_key === storyFilter),
    [logged, storyFilter]
  );

  async function submitDraft() {
    if (!form.jira_key || !form.summary.trim()) return;
    setSaving(true);
    try {
      await onSaveDraft(form);
      setForm(toFormValue(form.jira_key));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Defects</h1>
          <div className="v2-muted">Draft locally, attach evidence, then log to your bug system with queue-aware status.</div>
        </div>
        <div className="v2-actions">
          <select className="v2-input" value={storyFilter} onChange={(e) => setStoryFilter(e.target.value)} aria-label="Filter by Story">
            <option value="all">All stories</option>
            {issues.map((i) => (
              <option key={i.key} value={i.key}>{i.key}</option>
            ))}
          </select>
          <button type="button" className="v2-btn" onClick={onRefresh} disabled={loading}>{loading ? "..." : "Refresh"}</button>
        </div>
      </div>

      {statusMsg && <div className="v2-card" role="status">{statusMsg}</div>}
      {warningMsg && (
        <div className="v2-card" role="alert" style={{ borderColor: "#f59e0b", background: "#2b2110", color: "#fcd34d" }}>
          {warningMsg}
        </div>
      )}

      <div className="v2-kpi-grid">
        <div className="v2-card"><div className="v2-kpi-label">Drafts</div><div className="v2-kpi-value">{visibleDrafts.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Logged</div><div className="v2-kpi-value">{visibleLogged.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Queued</div><div className="v2-kpi-value">{queued.length}</div></div>
      </div>

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Draft Defect</h3>
          <div style={{ display: "grid", gap: 8 }}>
            <select className="v2-input" value={form.jira_key} onChange={(e) => setForm((v) => ({ ...v, jira_key: e.target.value }))} aria-label="Story key">
              {issues.map((i) => <option key={i.key} value={i.key}>{i.key}</option>)}
            </select>
            <input className="v2-input" placeholder="Summary" value={form.summary} onChange={(e) => setForm((v) => ({ ...v, summary: e.target.value }))} />
            <textarea className="v2-input" rows={3} placeholder="Repro steps / description" value={form.description} onChange={(e) => setForm((v) => ({ ...v, description: e.target.value }))} />
            <input className="v2-input" placeholder="Expected behavior" value={form.expected_behavior} onChange={(e) => setForm((v) => ({ ...v, expected_behavior: e.target.value }))} />
            <input className="v2-input" placeholder="Actual behavior" value={form.actual_behavior} onChange={(e) => setForm((v) => ({ ...v, actual_behavior: e.target.value }))} />
            <input className="v2-input" placeholder="Evidence paths (comma-separated)" value={form.evidence_paths} onChange={(e) => setForm((v) => ({ ...v, evidence_paths: e.target.value }))} />
            <select className="v2-input" value={form.classification} onChange={(e) => setForm((v) => ({ ...v, classification: e.target.value }))}>
              <option value="product_bug">product_bug</option>
              <option value="flake">flake</option>
              <option value="env_issue">env_issue</option>
            </select>
            <button type="button" className="v2-btn primary" onClick={() => void submitDraft()} disabled={saving || !form.summary.trim()}>
              {saving ? "Saving..." : "Save Draft"}
            </button>
          </div>
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">Drafts Pending Log</h3>
          {visibleDrafts.length === 0 ? (
            <p className="v2-muted">No drafts for current filter.</p>
          ) : (
            <ul className="v2-list">
              {visibleDrafts.map((d) => (
                <li key={d.id} style={{ display: "block" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                    <div>
                      <strong>{d.jira_key}</strong> — {d.summary}
                      <div className="v2-muted">{d.classification} • {d.status}{d.external_bug_key ? ` • ${d.external_bug_key}` : ""}</div>
                    </div>
                    <button type="button" className="v2-btn sm" onClick={() => void onLogDraft(d.id)} disabled={d.status === "logged"}>
                      {d.status === "logged" ? "Logged" : "Log Defect"}
                    </button>
                  </div>
                  {d.evidence_paths.length > 0 && <div className="v2-muted">Evidence: {d.evidence_paths.join(", ")}</div>}
                  {d.last_error && <div style={{ color: "var(--v2-warning)" }}>Queue warning: {d.last_error}</div>}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="v2-card">
        <h3 className="v2-section-title">Logged Defects</h3>
        {visibleLogged.length === 0 ? (
          <p className="v2-muted">No logged defects yet.</p>
        ) : (
          <table className="v2-table">
            <thead>
              <tr><th>Story</th><th>Summary</th><th>Class</th><th>Status</th><th>External ID</th></tr>
            </thead>
            <tbody>
              {visibleLogged.map((d) => (
                <tr key={d.id}>
                  <td>{d.jira_key || "-"}</td>
                  <td>{d.summary}</td>
                  <td>{d.classification}</td>
                  <td>{d.status}</td>
                  <td>{d.external_bug_key || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
