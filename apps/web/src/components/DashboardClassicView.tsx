"use client";
import React from "react";
import { DashboardData, NavTab, SubagentRunTrace, cardStyle } from "./types";

export function DashboardClassicView({
  dashboard,
  latestTrace,
  onNavigate,
}: {
  dashboard: DashboardData | null;
  latestTrace?: SubagentRunTrace | null;
  onNavigate?: (tab: NavTab) => void;
}) {
  const release = dashboard?.release;
  const actionCentre = dashboard?.action_centre || [];
  const recent = dashboard?.recent_activity || [];
  const criticalDefects =
    dashboard?.quality_metrics?.critical_defects?.value ??
    ((release?.open_p0_defects ?? 0) + (release?.open_p1_defects ?? 0));
  const confidence = dashboard?.agentic_pipeline_progress?.status === "blocked" ? 72 : 91;
  const trace = dashboard?.observability?.latest_trace || latestTrace;

  const go = (tab: NavTab) => {
    if (onNavigate) onNavigate(tab);
  };

  return (
    <section style={{ ...cardStyle, marginBottom: 0 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <h2 style={{ margin: 0, fontSize: 18 }}>Dashboard (Classic)</h2>
        <button onClick={() => go("release")} style={{ padding: "6px 10px", borderRadius: 6, background: "#1e293b", color: "#93c5fd", border: "1px solid #334155", fontSize: 12 }}>
          Release →
        </button>
      </div>
      <div className="grid-four" style={{ marginBottom: 12 }}>
        <div style={{ ...cardStyle, marginBottom: 0, padding: 12 }}>
          <div style={{ fontSize: 11, color: "#94a3b8" }}>Release Readiness</div>
          <div style={{ fontSize: 20, fontWeight: 700 }}>{dashboard?.release_health?.pass_rate_pct ?? 87}%</div>
        </div>
        <div style={{ ...cardStyle, marginBottom: 0, padding: 12 }}>
          <div style={{ fontSize: 11, color: "#94a3b8" }}>Critical Defects</div>
          <div style={{ fontSize: 20, fontWeight: 700 }}>{criticalDefects}</div>
        </div>
        <div style={{ ...cardStyle, marginBottom: 0, padding: 12 }}>
          <div style={{ fontSize: 11, color: "#94a3b8" }}>Autonomous Confidence</div>
          <div style={{ fontSize: 20, fontWeight: 700 }}>{confidence}</div>
        </div>
        <div style={{ ...cardStyle, marginBottom: 0, padding: 12 }}>
          <div style={{ fontSize: 11, color: "#94a3b8" }}>Trace Verdict</div>
          <div style={{ fontSize: 20, fontWeight: 700 }}>{trace?.final_verdict || "n/a"}</div>
        </div>
      </div>
      <div className="grid-two">
        <div style={{ ...cardStyle, marginBottom: 0 }}>
          <h3 style={{ marginTop: 0, fontSize: 15 }}>Action Center</h3>
          <div style={{ display: "grid", gap: 6 }}>
            {actionCentre.slice(0, 4).map((a) => (
              <button
                key={a.id}
                onClick={() => go(a.target_tab)}
                style={{ textAlign: "left", padding: "8px 10px", borderRadius: 6, border: "1px solid #1e293b", background: "#0b1020", color: "#e2e8f0", fontSize: 12 }}
              >
                {a.title}
              </button>
            ))}
            {actionCentre.length === 0 && <span style={{ fontSize: 12, color: "#94a3b8" }}>No pending actions</span>}
          </div>
        </div>
        <div style={{ ...cardStyle, marginBottom: 0 }}>
          <h3 style={{ marginTop: 0, fontSize: 15 }}>Recent Critical Events</h3>
          <div style={{ display: "grid", gap: 6 }}>
            {recent.slice(0, 4).map((r) => (
              <div key={r.id} style={{ padding: "8px 10px", borderRadius: 6, border: "1px solid #1e293b", background: "#0b1020", fontSize: 12 }}>
                {r.title}
              </div>
            ))}
            {recent.length === 0 && <span style={{ fontSize: 12, color: "#94a3b8" }}>No recent events</span>}
          </div>
        </div>
      </div>
    </section>
  );
}
