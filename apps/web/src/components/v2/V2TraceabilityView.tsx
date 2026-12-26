"use client";
import React, { useState } from "react";
import { CodeGraphInspectorPanel } from "../CodeGraphInspectorPanel";
import { TraceabilityData } from "../types";

export function V2TraceabilityView({
  apiBase,
  traceability,
  errorMsg,
  onRetry,
  onOpenDefects,
}: {
  apiBase: string;
  traceability: TraceabilityData;
  errorMsg?: string;
  onRetry: () => void;
  onOpenDefects: () => void;
}) {
  const [gapsOnly, setGapsOnly] = useState(false);
  const [selectedReqKey, setSelectedReqKey] = useState<string>("");
  const [showDag, setShowDag] = useState(false);
  const [testsPage, setTestsPage] = useState(1);
  const [testsPageSize, setTestsPageSize] = useState(25);

  const reqs = traceability.requirements || [];
  const tests = traceability.tests || [];
  const runs = traceability.runs || [];
  const defects = traceability.defects || [];

  const testsByReq = new Map<string, typeof tests>();
  for (const req of reqs) {
    const escapedKey = req.jira_key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const keyPattern = new RegExp(`(^|[^A-Z0-9])${escapedKey}([^A-Z0-9]|$)`, "i");
    const linked = tests.filter(
      (t) => t.requirement_id === req.id || keyPattern.test(t.title)
    );
    testsByReq.set(req.jira_key, linked);
  }

  const filteredReqs = gapsOnly
    ? reqs.filter((r) => r.status === "needs_po_clarification" || (testsByReq.get(r.jira_key)?.length || 0) === 0)
    : reqs;
  const activeReqKey = selectedReqKey || filteredReqs[0]?.jira_key || "";
  const activeReq = filteredReqs.find((r) => r.jira_key === activeReqKey) || null;
  const activeReqTests = testsByReq.get(activeReqKey) || [];
  const runsByTestId = new Map(runs.map((r) => [r.test_id, r]));
  const defectCountByReq = new Map<string, number>();
  const defectsByReq = new Map<string, string[]>();
  for (const req of reqs) {
    const linkedTests = testsByReq.get(req.jira_key) || [];
    const linkedRunIds = new Set(linkedTests.map((t) => runsByTestId.get(t.id)?.id).filter(Boolean));
    const linkedDefects = defects.filter((d) => linkedRunIds.has(d.run_id || ""));
    defectCountByReq.set(req.jira_key, linkedDefects.length);
    defectsByReq.set(req.jira_key, linkedDefects.map((d) => d.idempotency_key || d.id));
  }
  const totalTestPages = Math.max(1, Math.ceil(activeReqTests.length / testsPageSize));
  const safeTestPage = Math.min(testsPage, totalTestPages);
  const testStart = (safeTestPage - 1) * testsPageSize;
  const testEnd = Math.min(testStart + testsPageSize, activeReqTests.length);
  const visibleTests = activeReqTests.slice(testStart, testEnd);

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Requirement-to-Evidence Matrix</h1>
          <div className="v2-muted">End-to-end linkage across requirements, test cases, execution runs, and defects</div>
        </div>
        <div className="v2-actions">
          <button type="button" className="v2-btn" onClick={onRetry}>Refresh</button>
          <button
            type="button"
            className={`v2-btn ${gapsOnly ? "primary" : ""}`}
            onClick={() => setGapsOnly((v) => !v)}
          >
            {gapsOnly ? "Show All" : "Find Gaps"}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>{errorMsg}</span>
        </div>
      )}

      <div className="v2-kpi-grid">
        <div className="v2-card"><div className="v2-kpi-label">Requirements</div><div className="v2-kpi-value">{reqs.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Linked Tests</div><div className="v2-kpi-value">{tests.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Execution Runs</div><div className="v2-kpi-value">{runs.length}</div></div>
        <div className="v2-card"><div className="v2-kpi-label">Defects</div><div className="v2-kpi-value">{defects.length}</div></div>
      </div>

      <div className="v2-card">
        <h3 className="v2-section-title">Trace Matrix ({filteredReqs.length})</h3>
        {filteredReqs.length === 0 ? (
          <p className="v2-muted">No requirements match the current filter.</p>
        ) : (
          <table className="v2-table">
            <thead>
              <tr>
                <th>Requirement</th>
                <th>Title</th>
                <th>Linked Tests</th>
                <th>Defects</th>
                <th>INVEST</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredReqs.map((r) => {
                const isGap = r.status === "needs_po_clarification";
                return (
                  <tr
                    key={r.id}
                    onClick={() => {
                      setSelectedReqKey(r.jira_key);
                      setTestsPage(1);
                    }}
                    style={{
                      cursor: "pointer",
                      background: activeReqKey === r.jira_key ? "var(--v2-primary-soft)" : "transparent",
                      outline: activeReqKey === r.jira_key ? "1px solid var(--v2-primary)" : "none",
                    }}
                  >
                    <td><strong>{r.jira_key}</strong></td>
                    <td>{r.title}</td>
                    <td>{testsByReq.get(r.jira_key)?.length || 0}</td>
                    <td>{defectCountByReq.get(r.jira_key) || 0}</td>
                    <td>{r.invest_score}/12</td>
                    <td>
                      <span className={`v2-status ${isGap ? "orange" : "green"}`}>
                        {isGap ? "gap" : r.status}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      <div className="v2-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <h3 className="v2-section-title" style={{ margin: 0 }}>
            Requirement Coverage Detail {activeReq ? `(${activeReq.jira_key})` : ""}
          </h3>
          <select
            aria-label="Coverage rows per page"
            className="v2-input"
            value={testsPageSize}
            onChange={(e) => {
              setTestsPageSize(Number(e.target.value));
              setTestsPage(1);
            }}
          >
            <option value={10}>10 rows</option>
            <option value={25}>25 rows</option>
            <option value={50}>50 rows</option>
          </select>
        </div>
        {activeReq == null ? (
          <p className="v2-muted">No requirement selected.</p>
        ) : activeReqTests.length === 0 ? (
          <p className="v2-muted">No linked tests found for {activeReq.jira_key}.</p>
        ) : (
          <>
            <table className="v2-table">
              <thead>
                <tr>
                  <th>Test ID</th>
                  <th>Title</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Run Result</th>
                </tr>
              </thead>
              <tbody>
                {visibleTests.map((test) => {
                  const run = runsByTestId.get(test.id);
                  return (
                    <tr key={test.id}>
                      <td><strong>{test.id}</strong></td>
                      <td>{test.title}</td>
                      <td>{test.test_type.toUpperCase()}</td>
                      <td>{test.status}</td>
                      <td>{run ? `${run.passed_count}/${run.total_runs}` : "not executed"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <div className="v2-muted" style={{ marginTop: 8 }}>
              Linked defects: {(defectsByReq.get(activeReqKey) || []).length === 0 ? "none" : (defectsByReq.get(activeReqKey) || []).join(", ")}
            </div>
            <div className="v2-actions" style={{ justifyContent: "space-between", marginTop: 10 }}>
              <span className="v2-muted">Showing {testStart + 1}-{testEnd} of {activeReqTests.length}</span>
              <div style={{ display: "flex", gap: 6 }}>
                <button type="button" className="v2-btn sm" disabled={safeTestPage <= 1} onClick={() => setTestsPage((p) => Math.max(1, p - 1))}>
                  Prev
                </button>
                <span className="v2-chip">Page {safeTestPage}/{totalTestPages}</span>
                <button type="button" className="v2-btn sm" disabled={safeTestPage >= totalTestPages} onClick={() => setTestsPage((p) => Math.min(totalTestPages, p + 1))}>
                  Next
                </button>
              </div>
              <button type="button" className="v2-btn sm" onClick={onOpenDefects}>
                Open Defects →
              </button>
            </div>
          </>
        )}
      </div>

      <div className="v2-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
          <h3 className="v2-section-title" style={{ margin: 0 }}>Code &amp; Function DAG Navigator</h3>
          <button type="button" className={`v2-btn ${showDag ? "primary" : ""}`} onClick={() => setShowDag((v) => !v)}>
            {showDag ? "Hide DAG" : "Show DAG"}
          </button>
        </div>
        {showDag ? (
          <CodeGraphInspectorPanel apiBase={apiBase} variant="v2" />
        ) : (
          <p className="v2-muted">Use DAG when root-causing impact. Kept collapsed by default to prioritize requirement/test evidence.</p>
        )}
      </div>
    </>
  );
}
