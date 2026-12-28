"use client";
import React, { useState } from "react";
import { CodeGraphInspectorPanel } from "./CodeGraphInspectorPanel";
import { TraceabilityData, cardStyle } from "./types";

export function TraceabilityView({
  apiBase,
  traceability,
  onRetry,
  errorMsg,
}: {
  apiBase: string;
  traceability: TraceabilityData;
  onRetry?: () => void;
  errorMsg?: string;
}) {
  const [traceViewMode, setTraceViewMode] = useState<"graph" | "table">("graph");
  const [ticketFilter, setTicketFilter] = useState<string>("ALL");
  const [selectedNode, setSelectedNode] = useState<{ kind: string; title: string; fields: Record<string, string | number> } | null>(null);

  const reqs = (traceability.requirements || []).filter(
    (r) => ticketFilter === "ALL" || r.jira_key === ticketFilter
  );
  const ticketKeys = Array.from(new Set((traceability.requirements || []).map((r) => r.jira_key)));
  const tests = (traceability.tests || []).filter(
    (t) => ticketFilter === "ALL" || t.title.toUpperCase().includes(ticketFilter.toUpperCase())
  );
  const testIds = new Set(tests.map((t) => t.id));
  const runs = (traceability.runs || []).filter(
    (r) => ticketFilter === "ALL" || testIds.has(r.test_id)
  );
  const plans = traceability.test_plans || [];
  const defects = traceability.defects || [];

  return (
    <>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Traceability & Artifact Graph</h1>
          <p style={{ margin: "4px 0 0", color: "#94a3b8", fontSize: 14 }}>
            Persisted SQLite links: Requirement ↔ Plan ↔ Exploration ↔ Manual/Auto/SQL Tests ↔ Runs ↔ Defects
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <select
            aria-label="Filter by Jira ticket"
            value={ticketFilter}
            onChange={(e) => setTicketFilter(e.target.value)}
            style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid #334155", background: "#0b1020", color: "#e2e8f0", fontSize: 13 }}
          >
            <option value="ALL">All Tickets ({ticketKeys.length})</option>
            {ticketKeys.map((k) => (
              <option key={k} value={k}>{k}</option>
            ))}
          </select>
          <button onClick={() => setTraceViewMode("graph")} style={{ padding: "8px 14px", borderRadius: 8, border: "1px solid #334155", background: traceViewMode === "graph" ? "#2563eb" : "#131a2e", color: "#fff" }}>
            Graph View
          </button>
          <button onClick={() => setTraceViewMode("table")} style={{ padding: "8px 14px", borderRadius: 8, border: "1px solid #334155", background: traceViewMode === "table" ? "#2563eb" : "#131a2e", color: "#fff" }}>
            Table View
          </button>
        </div>
      </header>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {errorMsg}</span>
          {onRetry && (
            <button onClick={onRetry} style={{ padding: "6px 12px", borderRadius: 6, background: "#334155", color: "#fff", border: "none" }}>
              Retry
            </button>
          )}
        </div>
      )}

      {traceability.counts && (
        <div className="grid-four" style={{ marginBottom: 16 }}>
          {Object.entries(traceability.counts).map(([k, v]) => (
            <div key={k} style={{ ...cardStyle, marginBottom: 0, padding: 14, textAlign: "center" }}>
              <div style={{ fontSize: 11, color: "#94a3b8", textTransform: "uppercase" }}>{k.replace("_", " ")}</div>
              <div style={{ fontSize: 22, fontWeight: 700, color: "#38bdf8", marginTop: 4 }}>{v}</div>
            </div>
          ))}
        </div>
      )}

      {traceViewMode === "graph" && (
        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 18 }}>Interactive STLC Mind-Map (Click any node to inspect)</h2>
          <div style={{ display: "flex", alignItems: "center", gap: 12, overflowX: "auto", padding: "12px 4px" }}>
            {[
              {
                title: "Requirements",
                color: "#38bdf8",
                items: reqs.map((r) => ({
                  label: `${r.jira_key} (${r.status}, INVEST ${r.invest_score}/12)`,
                  detail: { kind: "Requirement", title: `${r.jira_key}: ${r.title}`, fields: { id: r.id, jira_key: r.jira_key, status: r.status, invest_score: `${r.invest_score}/12` } },
                })),
              },
              {
                title: "Test Plans",
                color: "#a78bfa",
                items: plans.map((p) => ({
                  label: `${p.id} (${p.status})`,
                  detail: { kind: "Test Plan", title: p.id, fields: { id: p.id, status: p.status, markdown_path: p.markdown_path } },
                })),
              },
              {
                title: "Tests (Manual/API/SQL)",
                color: "#60a5fa",
                items: tests.map((t) => ({
                  label: `[${t.test_type.toUpperCase()}] ${t.title}`,
                  detail: { kind: "Test Case", title: t.title, fields: { id: t.id, test_type: t.test_type, status: t.status, file_path: t.file_path || "manual" } },
                })),
              },
              {
                title: "5/5 Runs",
                color: "#4ade80",
                items: runs.map((r) => ({
                  label: `${r.passed_count}/${r.total_runs} passed`,
                  detail: { kind: "5/5 Execution Run", title: r.id, fields: { id: r.id, test_id: r.test_id, passed: `${r.passed_count}/${r.total_runs}`, artifact_dir: r.artifact_dir } },
                })),
              },
              {
                title: "Defects",
                color: "#f87171",
                items: defects.map((d) => ({
                  label: `${d.cluster_signature} (${d.approval_status})`,
                  detail: { kind: "Defect Draft", title: d.cluster_signature, fields: { id: d.id, approval_status: d.approval_status, evidence_bundle_path: d.evidence_bundle_path } },
                })),
              },
            ].map((col, idx, arr) => (
              <React.Fragment key={col.title}>
                <div style={{ minWidth: 175, background: "#0b1020", border: `1px solid ${col.color}`, borderRadius: 10, padding: 12 }}>
                  <div style={{ fontSize: 12, fontWeight: 700, color: col.color, marginBottom: 8 }}>
                    {col.title} ({col.items.length})
                  </div>
                  {col.items.length === 0 ? (
                    <div style={{ fontSize: 12, color: "#64748b" }}>None</div>
                  ) : (
                    col.items.slice(0, 5).map((item, i) => (
                      <button
                        key={i}
                        aria-label={`Traceability node ${item.detail.kind} ${item.detail.title}`}
                        onClick={() => setSelectedNode(item.detail)}
                        style={{ display: "block", width: "100%", textAlign: "left", background: "#131a2e", color: "#e2e8f0", border: "1px solid #1e293b", borderRadius: 6, padding: "6px 8px", fontSize: 11, marginBottom: 6 }}
                      >
                        {item.label.length > 38 ? `${item.label.slice(0, 38)}...` : item.label}
                      </button>
                    ))
                  )}
                </div>
                {idx < arr.length - 1 && <span style={{ color: "#64748b", fontSize: 20 }}>→</span>}
              </React.Fragment>
            ))}
          </div>
          {selectedNode && (
            <aside role="region" aria-label="Node detail drawer" style={{ marginTop: 12, padding: 14, background: "#0b1020", border: "1px solid #38bdf8", borderRadius: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <strong style={{ color: "#38bdf8", fontSize: 14 }}>
                  {selectedNode.kind}: {selectedNode.title}
                </strong>
                <button
                  onClick={() => setSelectedNode(null)}
                  style={{ padding: "4px 8px", borderRadius: 6, background: "#1e293b", color: "#cbd5e1", border: "none", fontSize: 12 }}
                >
                  Close
                </button>
              </div>
              <div style={{ display: "grid", gap: 4, fontSize: 12, color: "#cbd5e1" }}>
                {Object.entries(selectedNode.fields).map(([k, v]) => (
                  <div key={k}>
                    <span style={{ color: "#94a3b8" }}>{k}:</span> {String(v)}
                  </div>
                ))}
              </div>
            </aside>
          )}
        </section>
      )}

      {traceViewMode === "table" && (
        <>
          <section style={cardStyle}>
            <h2 style={{ marginTop: 0, fontSize: 18 }}>Requirements ({reqs.length})</h2>
            {reqs.length === 0 ? (
              <p style={{ color: "#94a3b8", fontSize: 14 }}>No persisted artifacts yet.</p>
            ) : (
              reqs.map((r) => (
                <div key={r.id} style={{ padding: "8px 0", borderBottom: "1px solid #1e293b", fontSize: 14 }}>
                  <strong>{r.jira_key}</strong>: {r.title} — <span style={{ color: "#38bdf8" }}>{r.status}</span> (INVEST {r.invest_score}/12)
                </div>
              ))
            )}
          </section>
          {tests.length > 0 && (
            <section style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 18 }}>Tracked Test Cases & Artifacts ({tests.length})</h2>
              {tests.map((t) => (
                <div key={t.id} style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, padding: "6px 0", borderBottom: "1px solid #1e293b", fontSize: 13 }}>
                  <span><strong>[{t.test_type.toUpperCase()}]</strong> {t.title}</span>
                  <span style={{ color: "#94a3b8" }}>{t.file_path || "manual"} ({t.status})</span>
                </div>
              ))}
            </section>
          )}
        </>
      )}

      <CodeGraphInspectorPanel apiBase={apiBase} variant="classic" />
    </>
  );
}
