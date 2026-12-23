"use client";
import React from "react";
import { DashboardData, SubagentRunTrace, cardStyle } from "./types";

function fmtVal(val: number | string | undefined | null, suffix = ""): string {
  if (val === undefined || val === null || val === "") return "N/A";
  return `${val}${suffix}`;
}

export function DashboardView({
  dashboard,
  onNewRun,
  loading = false,
  errorMsg,
  onRetry,
  latestTrace,
  onRefreshTrace,
  traceError,
  traceLoading = false,
}: {
  dashboard: DashboardData | null;
  onNewRun: () => void;
  loading?: boolean;
  errorMsg?: string;
  onRetry?: () => void;
  latestTrace?: SubagentRunTrace | null;
  onRefreshTrace?: () => void;
  traceError?: string;
  traceLoading?: boolean;
}) {
  const rel = dashboard?.release;
  const relDecision = rel?.decision;
  const relBadge = relDecision === "Go" ? "✓ Go" : relDecision === "Conditional-Go" ? "! Conditional-Go" : "✕ No-Go";
  const relColor = relDecision === "Go" ? "var(--status-ok)" : relDecision === "Conditional-Go" ? "var(--status-warn)" : "var(--status-err)";

  const flakeRatePct =
    dashboard?.execution_summary?.flake_rate_pct !== undefined
      ? dashboard.execution_summary.flake_rate_pct
      : dashboard
        ? Number((100 - dashboard.flake_free_pct).toFixed(1))
        : undefined;

  const execTotal = dashboard?.execution_summary?.tests_executed_total ?? dashboard?.counts.runs;
  const execPassed =
    dashboard?.execution_summary?.tests_passed ??
    (execTotal !== undefined && dashboard ? Math.round((execTotal * dashboard.flake_free_pct) / 100) : undefined);
  const execFailed =
    dashboard?.execution_summary?.tests_failed ??
    (execTotal !== undefined && execPassed !== undefined ? Math.max(0, execTotal - execPassed) : undefined);
  const execPassRate = dashboard?.execution_summary?.pass_rate_pct ?? dashboard?.flake_free_pct;

  const blockersList =
    dashboard?.blocker_details && dashboard.blocker_details.length > 0
      ? dashboard.blocker_details.slice(0, 3)
      : (rel?.blockers || []).slice(0, 3).map((b) => ({ severity: "critical", reason: b, owner: "N/A", age: "N/A" }));

  const delta = dashboard?.change_since_last_run;

  return (
    <>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>QA Pipeline Overview</h1>
          <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: 14 }}>
            One-look release decision, P0 risk gate, stability, execution summary, and run-over-run delta
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {onRetry && (
            <button
              onClick={onRetry}
              disabled={loading}
              aria-busy={loading}
              style={{ padding: "10px 14px", borderRadius: 8, background: "#1e293b", color: "var(--text-primary)", border: "1px solid #334155", fontWeight: 600 }}
            >
              {loading ? "Refreshing..." : "Refresh"}
            </button>
          )}
          <button
            onClick={onNewRun}
            style={{ padding: "10px 18px", borderRadius: 8, background: "#22c55e", color: "#052e16", fontWeight: 700, border: "none" }}
          >
            + New Verification Run
          </button>
        </div>
      </header>

      <div role="status" aria-live="polite" style={{ minHeight: 18, marginBottom: 8, fontSize: 12, color: "var(--accent-cyan)" }}>
        {loading ? "Refreshing dashboard metrics..." : ""}
      </div>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>
            ✕ {dashboard ? `Refresh failed (showing last loaded data): ${errorMsg}` : errorMsg}
          </span>
          {onRetry && (
            <button
              onClick={onRetry}
              disabled={loading}
              aria-busy={loading}
              style={{ padding: "6px 12px", borderRadius: 6, background: "#334155", color: "#fff", border: "none" }}
            >
              Retry
            </button>
          )}
        </div>
      )}

      {loading && !dashboard && (
        <div className="grid-four" aria-label="Loading dashboard metrics" style={{ marginBottom: 16 }}>
          <div className="skeleton-box" />
          <div className="skeleton-box" />
          <div className="skeleton-box" />
          <div className="skeleton-box" />
        </div>
      )}

      {!loading && !dashboard && !errorMsg && (
        <section style={cardStyle}>
          <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 14 }}>
            No dashboard metrics available yet. Run a ticket in the Verification Wizard to populate data.
          </p>
        </section>
      )}

      {dashboard && (
        <>
          {/* 1. Core One-Look Decision Widgets */}
          <div className="grid-four" style={{ marginBottom: 16 }}>
            <div style={{ ...cardStyle, marginBottom: 0 }}>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>A. Release Decision ({rel?.release_version || "N/A"})</div>
              <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: relColor }}>{relBadge}</div>
              <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>
                Confidence: {fmtVal(rel?.confidence_score, "/100")} • Evaluated: {fmtVal(rel?.last_evaluated_at)}
              </div>
            </div>

            <div style={{ ...cardStyle, marginBottom: 0 }}>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>B. Blockers</div>
              <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: blockersList.length > 0 ? "var(--status-err)" : "var(--status-ok)" }}>
                {blockersList.length === 0 ? "✓ 0" : `✕ ${blockersList.length}`}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 6 }}>
                {blockersList.length === 0 ? "No active release blockers" : `${blockersList.length} critical/active blocker(s)`}
              </div>
            </div>

            <div style={{ ...cardStyle, marginBottom: 0 }}>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>C. P0 Risk Gate</div>
              <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: "var(--accent-cyan)" }}>
                {fmtVal(rel?.p0_pass_rate, "%")} pass
              </div>
              <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 6 }}>
                Cov: {fmtVal(rel?.p0_coverage_pct, "%")} • Stale: {fmtVal(rel?.stale_p0_tests)} • Open P0: {fmtVal(rel?.open_p0_defects)}
              </div>
            </div>

            <div style={{ ...cardStyle, marginBottom: 0 }}>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>D. Stability</div>
              <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: (flakeRatePct ?? 0) === 0 ? "var(--status-ok)" : "var(--status-warn)" }}>
                {fmtVal(flakeRatePct, "%")} flake
              </div>
              <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 6 }}>
                Quarantined: {fmtVal(dashboard.quarantined_tests_count)} • New Flakes: {fmtVal(dashboard.new_flaky_tests_since_last_run)}
              </div>
            </div>
          </div>

          {/* Top 3 Blockers Strip (when blockers exist) */}
          {blockersList.length > 0 && (
            <section style={{ ...cardStyle, borderColor: "#7f1d1d", background: "#1b1116" }}>
              <h2 style={{ marginTop: 0, fontSize: 16, color: "var(--status-err)" }}>Top Blockers ({blockersList.length})</h2>
              {blockersList.map((b, idx) => (
                <div key={idx} style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, padding: "6px 0", borderBottom: "1px solid #3b1d24", fontSize: 13 }}>
                  <span>
                    <strong>[{(b.severity || "critical").toUpperCase()}]</strong> {b.reason}
                  </span>
                  <span style={{ color: "var(--text-muted)", fontSize: 12 }}>
                    Owner: {fmtVal(b.owner)} • Age: {fmtVal(b.age)}
                  </span>
                </div>
              ))}
            </section>
          )}

          {/* 2. Execution Summary Card + 3. Change Since Last Run Panel */}
          <div className="grid-two" style={{ marginBottom: 16 }}>
            <section style={{ ...cardStyle, marginBottom: 0 }}>
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Execution Summary</h2>
              <div className="grid-four" style={{ gap: 8 }}>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Executed</div>
                  <div style={{ fontSize: 18, fontWeight: 700 }}>{fmtVal(execTotal)}</div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Passed</div>
                  <div style={{ fontSize: 18, fontWeight: 700, color: "var(--status-ok)" }}>{fmtVal(execPassed)}</div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Failed</div>
                  <div style={{ fontSize: 18, fontWeight: 700, color: (execFailed ?? 0) > 0 ? "var(--status-err)" : "var(--text-primary)" }}>{fmtVal(execFailed)}</div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Skipped</div>
                  <div style={{ fontSize: 18, fontWeight: 700 }}>{fmtVal(dashboard.execution_summary?.tests_skipped)}</div>
                </div>
              </div>
              <div style={{ marginTop: 12, fontSize: 12, color: "var(--text-muted)", display: "flex", flexWrap: "wrap", gap: 14 }}>
                <span>Pass Rate: <strong>{fmtVal(execPassRate, "%")}</strong></span>
                <span>Duration: <strong>{fmtVal(dashboard.execution_summary?.execution_duration_sec, "s")}</strong></span>
                <span>Retries: <strong>{fmtVal(dashboard.execution_summary?.retry_count)}</strong></span>
                <span>Flake: <strong>{fmtVal(flakeRatePct, "%")}</strong></span>
              </div>
            </section>

            <section style={{ ...cardStyle, marginBottom: 0 }}>
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Change Since Last Run</h2>
              <div className="grid-three" style={{ gap: 8 }}>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>New Failures</div>
                  <div style={{ fontSize: 16, fontWeight: 700 }}>{fmtVal(delta?.new_failures_count)}</div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Resolved</div>
                  <div style={{ fontSize: 16, fontWeight: 700, color: "var(--status-ok)" }}>{fmtVal(delta?.resolved_failures_count)}</div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>New Defects</div>
                  <div style={{ fontSize: 16, fontWeight: 700 }}>{fmtVal(delta?.new_defects_count)}</div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Pass → Fail</div>
                  <div style={{ fontSize: 16, fontWeight: 700 }}>{fmtVal(delta?.pass_to_fail_count)}</div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Fail → Pass</div>
                  <div style={{ fontSize: 16, fontWeight: 700, color: "var(--status-ok)" }}>{fmtVal(delta?.fail_to_pass_count)}</div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>New Blockers</div>
                  <div style={{ fontSize: 16, fontWeight: 700 }}>{fmtVal(delta?.new_blockers_count)}</div>
                </div>
              </div>
              <div style={{ marginTop: 10, fontSize: 11, color: "var(--text-muted)" }}>
                Reopened Defects: {fmtVal(delta?.reopened_defects_count)} • Coverage Split: M:{dashboard.test_types.manual} API:{dashboard.test_types.api} SQL:{dashboard.test_types.sql} UI:{dashboard.test_types.ui}
              </div>
            </section>
          </div>

          {/* NFR Specialist Gate Summary */}
          <section style={cardStyle}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
              <h2 style={{ margin: 0, fontSize: 17 }}>NFR Gate (Security • Performance • UX)</h2>
              <span style={{ fontSize: 13, fontWeight: 700, color: !dashboard.latest_nfr ? "var(--text-muted)" : dashboard.latest_nfr.overall_passed ? "var(--status-ok)" : "var(--status-err)" }}>
                {!dashboard.latest_nfr ? "Not Run" : dashboard.latest_nfr.overall_passed ? "✓ PASS" : "✕ FAIL"}
              </span>
            </div>
            {!dashboard.latest_nfr ? (
              <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                No NFR run or external import recorded yet. Open <strong>NFR Specialists</strong> to run probes or import k6/SARIF results.
              </div>
            ) : (
              <div className="grid-three" style={{ gap: 10 }}>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8, fontSize: 13 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Security</div>
                  <div style={{ fontWeight: 700, color: dashboard.latest_nfr.security ? (dashboard.latest_nfr.security.passed ? "var(--status-ok)" : "var(--status-err)") : "var(--text-muted)" }}>
                    {dashboard.latest_nfr.security ? (dashboard.latest_nfr.security.passed ? "✓ PASS" : `✕ Crit:${dashboard.latest_nfr.security.critical_count} High:${dashboard.latest_nfr.security.high_count}`) : "N/A"}
                  </div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8, fontSize: 13 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Performance (p95)</div>
                  <div style={{ fontWeight: 700, color: dashboard.latest_nfr.performance ? (dashboard.latest_nfr.performance.passed ? "var(--status-ok)" : "var(--status-err)") : "var(--text-muted)" }}>
                    {dashboard.latest_nfr.performance?.metrics[0]
                      ? `${dashboard.latest_nfr.performance.metrics[0].p95_ms} ms (${dashboard.latest_nfr.performance.passed ? "✓" : "✕"})`
                      : "N/A"}
                  </div>
                </div>
                <div style={{ padding: 10, background: "var(--bg-inset)", borderRadius: 8, fontSize: 13 }}>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Usability & UX</div>
                  <div style={{ fontWeight: 700, color: dashboard.latest_nfr.usability ? (dashboard.latest_nfr.usability.passed ? "var(--status-ok)" : "var(--status-err)") : "var(--text-muted)" }}>
                    {dashboard.latest_nfr.usability ? dashboard.latest_nfr.usability.summary : "N/A"}
                  </div>
                </div>
              </div>
            )}
          </section>

          {/* Recent Activity Lists */}
          <div className="grid-two">
            <section style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Recent Requirements ({dashboard.counts.requirements || 0})</h2>
              {dashboard.recent_requirements.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: 13 }}>No stories verified yet. Click &quot;+ New Verification Run&quot; to start.</p>
              ) : (
                dashboard.recent_requirements.map((r) => (
                  <div key={r.id} style={{ padding: "8px 0", borderBottom: "1px solid #1e293b", fontSize: 13, display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <span><strong>{r.jira_key}</strong>: {r.title}</span>
                    <span style={{ color: "var(--accent-cyan)" }}>{r.status}</span>
                  </div>
                ))
              )}
            </section>
            <section style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Recent Defect Drafts ({dashboard.counts.defects || 0})</h2>
              {dashboard.recent_defects.length === 0 ? (
                <p style={{ color: "var(--status-ok)", fontSize: 13 }}>✓ Zero open defects detected.</p>
              ) : (
                dashboard.recent_defects.map((d) => (
                  <div key={d.id} style={{ padding: "8px 0", borderBottom: "1px solid #1e293b", fontSize: 13, display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <span>{d.cluster_signature}</span>
                    <span style={{ color: "var(--status-err)" }}>{d.approval_status}</span>
                  </div>
                ))
              )}
            </section>
          </div>
        </>
      )}

      {/* Subagent Assignment Trace (Pre-2.3a Observability — always visible regardless of dashboard metrics) */}
      <section style={cardStyle}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
          <h2 style={{ margin: 0, fontSize: 17 }}>Subagent Assignment Trace</h2>
          {onRefreshTrace && (
            <button
              onClick={onRefreshTrace}
              disabled={traceLoading}
              aria-busy={traceLoading}
              style={{ padding: "6px 12px", borderRadius: 6, background: "#1e293b", color: "var(--text-primary)", border: "1px solid #334155", fontSize: 12 }}
            >
              {traceLoading ? "Refreshing..." : "Refresh Trace"}
            </button>
          )}
        </div>
        {traceError && (
          <div role="alert" style={{ marginBottom: 10, padding: "8px 12px", borderRadius: 6, border: "1px solid #ef4444", background: "#261217", color: "#fca5a5", fontSize: 13 }}>
            ✕ {traceError}
          </div>
        )}
        {!latestTrace ? (
          <div style={{ fontSize: 13, color: "var(--text-muted)" }}>No trace yet</div>
        ) : (
          <>
            <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 10, display: "flex", flexWrap: "wrap", gap: 12 }}>
              <span>Run: <code>{latestTrace.run_id}</code></span>
              <span>Verdict: <strong style={{ color: latestTrace.final_verdict === "passed" ? "var(--status-ok)" : "var(--status-err)" }}>{latestTrace.final_verdict}</strong></span>
              <span>Created: {new Date(latestTrace.created_at).toLocaleString()}</span>
            </div>
            <div className="table-wrap">
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
                <thead>
                  <tr style={{ textAlign: "left", borderBottom: "1px solid #334155", color: "var(--text-muted)" }}>
                    <th style={{ padding: "6px 8px" }}>Skill</th>
                    <th style={{ padding: "6px 8px" }}>Execution</th>
                    <th style={{ padding: "6px 8px" }}>Tier</th>
                    <th style={{ padding: "6px 8px" }}>Status</th>
                    <th style={{ padding: "6px 8px" }}>Turns</th>
                    <th style={{ padding: "6px 8px" }}>Repairs</th>
                  </tr>
                </thead>
                <tbody>
                  {latestTrace.events.map((ev, idx) => (
                    <tr key={`${ev.skill_name}-${ev.status}-${idx}`} style={{ borderBottom: "1px solid #1e293b" }}>
                      <td style={{ padding: "6px 8px" }}><code>{ev.skill_name}</code></td>
                      <td style={{ padding: "6px 8px" }}>{ev.execution}</td>
                      <td style={{ padding: "6px 8px" }}>{ev.model_tier}</td>
                      <td style={{ padding: "6px 8px", color: ev.status === "completed" ? "var(--status-ok)" : ev.status === "started" ? "#38bdf8" : "var(--status-err)" }}>{ev.status}</td>
                      <td style={{ padding: "6px 8px" }}>{ev.turns_used}</td>
                      <td style={{ padding: "6px 8px" }}>{ev.repair_attempts}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </>
  );
}
