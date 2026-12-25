"use client";
import React from "react";
import { DashboardData, NavTab, SubagentRunTrace, cardStyle, inputStyle } from "./types";

function verdictBadgeStyle(decision?: string): { label: string; color: string; bg: string } {
  if (decision === "Go") return { label: "Go", color: "#4ade80", bg: "#052e16" };
  if (decision === "Conditional-Go") return { label: "Conditional Go", color: "#fbbf24", bg: "#422006" };
  return { label: "No-Go", color: "#f87171", bg: "#450a0a" };
}

function MetricRingCard({
  title,
  value,
  suffix = "%",
  numerator,
  denominator,
  source,
  windowLabel,
  accent = "#38bdf8",
}: {
  title: string;
  value: number | undefined;
  suffix?: string;
  numerator?: number;
  denominator?: number;
  source?: string;
  windowLabel?: string;
  accent?: string;
}) {
  const displayVal = value === undefined ? "N/A" : `${value}${suffix}`;
  const pct = suffix === "%" && typeof value === "number" ? Math.max(0, Math.min(100, value)) : value && value > 0 ? 100 : 0;
  const r = 20;
  const circ = 2 * Math.PI * r;
  const dash = (pct / 100) * circ;

  return (
    <div style={{ ...cardStyle, marginBottom: 0, padding: 16, display: "flex", alignItems: "center", gap: 14 }}>
      <svg width="52" height="52" viewBox="0 0 52 52" aria-hidden="true" style={{ flexShrink: 0 }}>
        <circle cx="26" cy="26" r={r} fill="none" stroke="#1e293b" strokeWidth="5" />
        <circle
          cx="26"
          cy="26"
          r={r}
          fill="none"
          stroke={accent}
          strokeWidth="5"
          strokeDasharray={`${dash} ${circ}`}
          strokeLinecap="round"
          transform="rotate(-90 26 26)"
        />
      </svg>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 20, fontWeight: 700, color: "#f8fafc" }}>{displayVal}</div>
        <div style={{ fontSize: 12, fontWeight: 600, color: "#cbd5e1" }}>{title}</div>
        <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>
          {numerator !== undefined && denominator !== undefined ? `${numerator}/${denominator} • ` : ""}
          {source || "sqlite"}{windowLabel ? ` (${windowLabel})` : ""}
        </div>
      </div>
    </div>
  );
}

export function DashboardView({
  dashboard,
  onNewRun,
  onRunNewCampaign,
  onNavigate,
  windowFilter = "all",
  onWindowChange,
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
  onRunNewCampaign?: () => void;
  onNavigate?: (tab: NavTab) => void;
  windowFilter?: "all" | "24h" | "7d";
  onWindowChange?: (w: "all" | "24h" | "7d") => void;
  loading?: boolean;
  errorMsg?: string;
  onRetry?: () => void;
  latestTrace?: SubagentRunTrace | null;
  onRefreshTrace?: () => void;
  traceError?: string;
  traceLoading?: boolean;
}) {
  const rel = dashboard?.release;
  const rh = dashboard?.release_health;
  const badge = verdictBadgeStyle(rh?.verdict || rel?.decision);
  const env = dashboard?.environment;
  const qm = dashboard?.quality_metrics;
  const camps = dashboard?.regression_campaigns;
  const pipe = dashboard?.agentic_pipeline_progress;
  const cov = dashboard?.coverage;
  const actions = dashboard?.action_centre || [];
  const activity = dashboard?.recent_activity || [];
  const nba = dashboard?.next_best_actions?.[0];
  const trace = dashboard?.observability?.latest_trace || latestTrace;
  const sprintRd = dashboard?.active_sprint_readiness;

  const goTab = (tab: NavTab) => {
    if (onNavigate) onNavigate(tab);
  };

  return (
    <>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 18 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <h1 style={{ margin: 0, fontSize: 24 }}>QA Pipeline Overview</h1>
            {env && (
              <span
                style={{
                  fontSize: 11,
                  fontWeight: 700,
                  padding: "3px 8px",
                  borderRadius: 999,
                  background: env.is_prod ? "#450a0a" : "#0f172a",
                  color: env.is_prod ? "#fca5a5" : "#7dd3fc",
                  border: `1px solid ${env.is_prod ? "#ef4444" : "#334155"}`,
                }}
              >
                {env.name} • {env.status_label}
              </span>
            )}
          </div>
          <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: 13 }}>
            Agentic QA Control Centre — Release Health, Action Centre, Campaigns &amp; Live Traceability
            {dashboard?.last_updated ? ` • Updated ${new Date(dashboard.last_updated).toLocaleTimeString()}` : ""}
          </p>
        </div>

        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          {onWindowChange && (
            <select
              aria-label="Dashboard Time Window"
              value={windowFilter}
              onChange={(e) => onWindowChange(e.target.value as "all" | "24h" | "7d")}
              style={{ ...inputStyle, padding: "7px 10px", fontSize: 12 }}
            >
              <option value="all">All Time</option>
              <option value="24h">Last 24 Hours</option>
              <option value="7d">Last 7 Days</option>
            </select>
          )}
          {onRetry && (
            <button
              onClick={onRetry}
              disabled={loading}
              aria-busy={loading}
              style={{ padding: "8px 12px", borderRadius: 8, background: "#1e293b", color: "var(--text-primary)", border: "1px solid #334155", fontWeight: 600, fontSize: 13 }}
            >
              {loading ? "Refreshing..." : "Refresh"}
            </button>
          )}
          <button
            onClick={onRunNewCampaign || onNewRun}
            style={{ padding: "8px 14px", borderRadius: 8, background: "#2563eb", color: "#fff", border: "none", fontWeight: 600, fontSize: 13 }}
          >
            Run New Campaign
          </button>
        </div>
      </header>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px" }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {errorMsg}</span>
        </div>
      )}

      {dashboard && (
        <>
          {/* Row 1: Release Health + Action Centre */}
          <div className="grid-two" style={{ marginBottom: 16 }}>
            <section style={{ ...cardStyle, marginBottom: 0 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>A. Release Health</h2>
                <span style={{ fontSize: 12, fontWeight: 700, padding: "4px 10px", borderRadius: 999, color: badge.color, background: badge.bg }}>
                  {badge.label}
                </span>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 12, marginBottom: 14 }}>
                <div>
                  <div style={{ fontSize: 24, fontWeight: 700, color: "#4ade80" }}>
                    {rh ? `${rh.tests_passed}/${rh.tests_total}` : `${dashboard.counts.runs || 0}`}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Runs Passed</div>
                </div>
                <div>
                  <div style={{ fontSize: 24, fontWeight: 700, color: "#fbbf24" }}>{rh?.open_risks ?? ((rel?.open_p0_defects ?? 0) + (rel?.open_p1_defects ?? 0))}</div>
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Open Risks</div>
                </div>
                <div>
                  <div style={{ fontSize: 24, fontWeight: 700, color: "#f87171" }}>{rh?.pending_gates ?? rel?.blockers.length ?? 0}</div>
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Pending Gates</div>
                </div>
              </div>
              <div style={{ fontSize: 12, fontWeight: 600, color: "#cbd5e1", marginBottom: 6 }}>Release Conditions</div>
              <div style={{ display: "grid", gap: 6 }}>
                {(rh?.conditions || []).map((c) => (
                  <div key={c.label} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
                    <span style={{
                      padding: "2px 8px",
                      borderRadius: 999,
                      fontWeight: 600,
                      background: c.status === "passed" ? "#052e16" : c.status === "blocked" ? "#450a0a" : "#422006",
                      color: c.status === "passed" ? "#4ade80" : c.status === "blocked" ? "#f87171" : "#fbbf24",
                    }}>
                      {c.status}
                    </span>
                    <span style={{ color: "#e2e8f0" }}>{c.label}</span>
                  </div>
                ))}
              </div>
            </section>

            <section style={{ ...cardStyle, marginBottom: 0 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>B. Action Centre</h2>
                <span style={{ fontSize: 11, fontWeight: 700, padding: "3px 8px", borderRadius: 999, background: "#422006", color: "#fbbf24" }}>
                  {actions.length} Action{actions.length === 1 ? "" : "s"}
                </span>
              </div>
              {actions.length === 0 ? (
                <p style={{ color: "var(--status-ok)", fontSize: 13, margin: 0 }}>✓ All operational and QA gates are clear.</p>
              ) : (
                <div style={{ display: "grid", gap: 8 }}>
                  {actions.slice(0, 4).map((a) => {
                    const isOps = a.category === "operational_alert";
                    return (
                      <div key={a.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, padding: 10, borderRadius: 8, background: "#0b1020", border: `1px solid ${isOps ? "#7f1d1d" : "#1e293b"}` }}>
                        <div style={{ minWidth: 0 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                            <span style={{ fontSize: 10, fontWeight: 700, padding: "2px 6px", borderRadius: 4, background: isOps ? "#450a0a" : "#172554", color: isOps ? "#fca5a5" : "#93c5fd" }}>
                              {isOps ? "OPS ALERT" : "QA WORKFLOW"}
                            </span>
                            <strong style={{ fontSize: 13 }}>{a.title}</strong>
                          </div>
                          <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 3 }}>
                            Owner: {a.owner} • {a.source}
                          </div>
                        </div>
                        <button
                          onClick={() => goTab(a.target_tab)}
                          style={{ padding: "5px 10px", borderRadius: 6, background: "#fbbf24", color: "#0f172a", border: "none", fontWeight: 700, fontSize: 11, flexShrink: 0 }}
                        >
                          Review →
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </div>

          {/* Row 2: 4-col Quality Metrics */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 12, marginBottom: 16 }}>
            <MetricRingCard
              title="Execution Pass Rate"
              value={qm?.execution_pass_rate.value ?? dashboard.flake_free_pct}
              numerator={qm?.execution_pass_rate.numerator}
              denominator={qm?.execution_pass_rate.denominator}
              source={qm?.execution_pass_rate.source}
              windowLabel={qm?.execution_pass_rate.window}
              accent="#4ade80"
            />
            <MetricRingCard
              title="Requirement Coverage"
              value={qm?.requirement_coverage.value ?? cov?.coverage_pct}
              numerator={qm?.requirement_coverage.numerator}
              denominator={qm?.requirement_coverage.denominator}
              source={qm?.requirement_coverage.source}
              accent="#38bdf8"
            />
            <MetricRingCard
              title="Open Defects"
              value={qm?.critical_defects.value ?? ((rel?.open_p0_defects ?? 0) + (rel?.open_p1_defects ?? 0))}
              suffix=""
              numerator={qm?.critical_defects.numerator}
              denominator={qm?.critical_defects.denominator}
              source={qm?.critical_defects.source}
              windowLabel={qm?.critical_defects.window}
              accent="#a78bfa"
            />
            <MetricRingCard
              title="Automation Stability"
              value={qm?.automation_stability.value ?? dashboard.flake_free_pct}
              numerator={qm?.automation_stability.numerator}
              denominator={qm?.automation_stability.denominator}
              source={qm?.automation_stability.source}
              accent="#2dd4bf"
            />
          </div>

          {/* Row 3: 3-col Campaigns | Pipeline Progress | Coverage + Recent Activity */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16, marginBottom: 16 }}>
            <section style={{ ...cardStyle, marginBottom: 0 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>G. Regression Campaigns</h2>
                <button onClick={() => goTab("campaigns")} style={{ background: "none", border: "none", color: "#38bdf8", fontSize: 12, cursor: "pointer" }}>
                  View All →
                </button>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, marginBottom: 12 }}>
                <div><strong>{camps?.total ?? 0}</strong><div style={{ fontSize: 11, color: "var(--text-muted)" }}>Total</div></div>
                <div><strong style={{ color: "#4ade80" }}>{camps?.completed ?? 0}</strong><div style={{ fontSize: 11, color: "var(--text-muted)" }}>Completed</div></div>
                <div><strong style={{ color: "#fbbf24" }}>{(camps?.in_progress ?? 0) + (camps?.pending ?? 0)}</strong><div style={{ fontSize: 11, color: "var(--text-muted)" }}>Pending</div></div>
              </div>
              {(camps?.items || []).length === 0 ? (
                <p style={{ fontSize: 12, color: "var(--text-muted)", margin: 0 }}>No campaigns defined yet.</p>
              ) : (
                <div style={{ display: "grid", gap: 8 }}>
                  {(camps?.items || []).slice(0, 3).map((c) => {
                    const passPct = c.latest_run?.summary?.pass_rate_pct ?? 0;
                    return (
                      <div key={c.id} style={{ padding: 8, borderRadius: 8, background: "#0b1020", border: "1px solid #1e293b" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                          <strong>{c.name}</strong>
                          <span style={{ color: c.latest_run ? "#4ade80" : "#94a3b8" }}>
                            {c.latest_run ? c.latest_run.verdict.toUpperCase() : "SCHEDULED"}
                          </span>
                        </div>
                        <div style={{ fontSize: 11, color: "var(--text-muted)", margin: "3px 0 5px" }}>
                          {c.story_keys.length} stories • {c.risk_scope}
                        </div>
                        <div style={{ height: 5, borderRadius: 999, background: "#1e293b", overflow: "hidden" }}>
                          <div style={{ width: `${Math.min(100, passPct)}%`, height: "100%", background: "#22c55e" }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            <section style={{ ...cardStyle, marginBottom: 0 }}>
              <h2 style={{ margin: "0 0 10px", fontSize: 16 }}>D. Agentic Pipeline Progress</h2>
              {!pipe || pipe.steps.length === 0 ? (
                <p style={{ fontSize: 12, color: "var(--text-muted)", margin: 0 }}>No pipeline run recorded yet.</p>
              ) : (
                <>
                  <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 8 }}>
                    {pipe.jira_key} • <code>{pipe.run_id}</code> ({pipe.status})
                  </div>
                  <div style={{ display: "grid", gap: 6 }}>
                    {pipe.steps.map((s) => (
                      <div key={s.step_id} style={{ display: "flex", justifyContent: "space-between", fontSize: 12, padding: "4px 8px", borderRadius: 6, background: "#0b1020" }}>
                        <span>{s.title}</span>
                        <span style={{ color: s.state === "completed" ? "#4ade80" : "#94a3b8" }}>{s.state}</span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </section>

            <div style={{ display: "grid", gap: 12 }}>
              <section style={{ ...cardStyle, marginBottom: 0 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <h2 style={{ margin: 0, fontSize: 16 }}>E. Requirement &amp; Test Coverage</h2>
                  <button onClick={() => goTab("traceability")} style={{ background: "none", border: "none", color: "#38bdf8", fontSize: 12, cursor: "pointer" }}>
                    View Details →
                  </button>
                </div>
                <div style={{ display: "flex", gap: 16, fontSize: 12 }}>
                  <div><strong style={{ color: "#4ade80" }}>{cov?.covered ?? 0}</strong> Covered</div>
                  <div><strong style={{ color: "#fbbf24" }}>{cov?.needs_attention ?? 0}</strong> Needs Attention</div>
                  <div><strong style={{ color: "#94a3b8" }}>{cov?.not_tested ?? 0}</strong> Not Tested</div>
                </div>
              </section>

              <section style={{ ...cardStyle, marginBottom: 0 }}>
                <h2 style={{ margin: "0 0 8px", fontSize: 16 }}>F. Recent Activity</h2>
                {activity.length === 0 ? (
                  <p style={{ fontSize: 12, color: "var(--text-muted)", margin: 0 }}>No activity in selected window.</p>
                ) : (
                  <div style={{ display: "grid", gap: 6 }}>
                    {activity.slice(0, 5).map((ev) => (
                      <div key={ev.id} style={{ fontSize: 11, display: "flex", justifyContent: "space-between", gap: 8 }}>
                        <span style={{ color: "#e2e8f0" }}>{ev.title}</span>
                        <span style={{ color: "var(--text-muted)", flexShrink: 0 }}>{new Date(ev.timestamp).toLocaleTimeString()}</span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          </div>

          {/* Row 4: Next Best Action Banner */}
          {nba && (
            <section style={{ ...cardStyle, background: "linear-gradient(90deg, #1e1b4b, #131a2e)", borderColor: "#6366f1", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div>
                <div style={{ fontSize: 11, fontWeight: 700, color: "#a5b4fc", textTransform: "uppercase" }}>Next Best Action</div>
                <div style={{ fontSize: 14, fontWeight: 600 }}>{nba.title} — {nba.action}</div>
              </div>
              <button
                onClick={() => goTab(nba.target_tab)}
                style={{ padding: "8px 14px", borderRadius: 8, background: "#7c3aed", color: "#fff", border: "none", fontWeight: 600, fontSize: 13 }}
              >
                View Details →
              </button>
            </section>
          )}

          {/* Active Sprint Readiness (separate from Release Health) */}
          {sprintRd && (
            <section style={{ ...cardStyle, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", padding: "14px 18px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <strong style={{ fontSize: 14 }}>
                  Active Sprint: {sprintRd.sprint_name} ({sprintRd.sprint_state})
                </strong>
                <span style={{
                  fontSize: 11,
                  fontWeight: 700,
                  padding: "2px 8px",
                  borderRadius: 999,
                  background: sprintRd.readiness_verdict === "ready" ? "#052e16" : sprintRd.readiness_verdict === "blocked" ? "#450a0a" : "#422006",
                  color: sprintRd.readiness_verdict === "ready" ? "#4ade80" : sprintRd.readiness_verdict === "blocked" ? "#f87171" : "#fbbf24",
                }}>
                  {sprintRd.readiness_verdict.replace("_", " ").toUpperCase()}
                </span>
                <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  Verified: <strong style={{ color: "#4ade80" }}>{sprintRd.verified_stories}</strong> •
                  Blocked: <strong style={{ color: "#f87171" }}>{sprintRd.blocked_stories}</strong> •
                  Uncovered: <strong style={{ color: "#fbbf24" }}>{sprintRd.uncovered_stories}</strong> •
                  Unexecuted: <strong style={{ color: "#cbd5e1" }}>{sprintRd.unexecuted_stories}</strong>
                </span>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  onClick={() => goTab("requirements")}
                  style={{ padding: "6px 10px", borderRadius: 6, background: "#1e293b", color: "#93c5fd", border: "1px solid #334155", fontSize: 12, fontWeight: 600 }}
                >
                  Inspect Stories →
                </button>
                <button
                  onClick={() => goTab("campaigns")}
                  style={{ padding: "6px 10px", borderRadius: 6, background: "#1e293b", color: "#93c5fd", border: "1px solid #334155", fontSize: 12, fontWeight: 600 }}
                >
                  View Sprint Runs →
                </button>
              </div>
            </section>
          )}
        </>
      )}

      {/* Collapsible Observability: Subagent Assignment Trace */}
      <details style={{ ...cardStyle, marginTop: 4 }}>
        <summary style={{ cursor: "pointer", fontWeight: 700, fontSize: 15, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span>
            Subagent Assignment Trace
            {trace
              ? ` • ${trace.run_id} (${trace.final_verdict}) • deduped=${trace.deduped_count ?? 0} • handoffs=${trace.handoff_edges?.length ?? 0} • fallbacks=${trace.fallback_count ?? 0} • ${trace.total_latency_ms ?? 0}ms`
              : " (No trace yet)"}
          </span>
        </summary>
        <div style={{ marginTop: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
              Latest router execution telemetry (redacted, no raw prompts)
            </span>
            {onRefreshTrace && (
              <button
                onClick={onRefreshTrace}
                disabled={traceLoading}
                style={{ padding: "6px 12px", borderRadius: 8, background: "#1e293b", color: "var(--text-primary)", border: "1px solid #334155", fontSize: 12, fontWeight: 600 }}
              >
                {traceLoading ? "Refreshing..." : "Refresh Trace"}
              </button>
            )}
          </div>
          {traceError && <p role="alert" style={{ color: "#fca5a5", fontSize: 12 }}>✕ {traceError}</p>}
          {!trace ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13, margin: 0 }}>No trace yet.</p>
          ) : (
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
              <thead>
                <tr style={{ textAlign: "left", color: "var(--text-muted)", borderBottom: "1px solid #26314f" }}>
                  <th style={{ padding: "6px 8px" }}>Skill</th>
                  <th style={{ padding: "6px 8px" }}>Execution</th>
                  <th style={{ padding: "6px 8px" }}>Tier</th>
                  <th style={{ padding: "6px 8px" }}>Status</th>
                  <th style={{ padding: "6px 8px" }}>Turns</th>
                  <th style={{ padding: "6px 8px" }}>Fallback</th>
                  <th style={{ padding: "6px 8px" }}>Latency</th>
                </tr>
              </thead>
              <tbody>
                {trace.events.map((ev, idx) => (
                  <tr key={`${ev.skill_name}-${idx}`} style={{ borderBottom: "1px solid #1e293b" }}>
                    <td style={{ padding: "6px 8px", fontWeight: 600 }}>{ev.skill_name}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.execution}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.model_tier}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.status}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.turns_used}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.fallback_used ? "yes" : "no"}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.latency_ms ?? 0}ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </details>
    </>
  );
}
