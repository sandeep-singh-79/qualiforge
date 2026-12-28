"use client";
import React from "react";
import Link from "next/link";
import { EnvironmentProfile, V2NavTab } from "../types";

const NAV_GROUPS: Array<{
  title: string;
  items: Array<{ id: V2NavTab; label: string }>;
}> = [
  {
    title: "Quality & Release",
    items: [
      { id: "dashboard", label: "Dashboard" },
      { id: "action-center", label: "Action Center" },
      { id: "traceability", label: "Traceability" },
      { id: "release", label: "Release Readiness" },
    ],
  },
  {
    title: "Planning",
    items: [
      { id: "requirements", label: "Requirements" },
      { id: "test-design", label: "Test Plan & Design" },
      { id: "test-data", label: "Test Data" },
      { id: "defects", label: "Defects" },
    ],
  },
  {
    title: "Execution",
    items: [
      { id: "run-center", label: "Run Center" },
      { id: "live-monitor", label: "Live Monitor" },
      { id: "results", label: "Results" },
      { id: "nfr", label: "NFR Specialists" },
      { id: "campaigns", label: "Campaigns" },
    ],
  },
  {
    title: "Admin",
    items: [{ id: "configs", label: "Configs" }],
  },
];

const TAB_TITLES: Record<V2NavTab, string> = {
  requirements: "Requirements & Spec Health",
  "test-design": "Test Design",
  "test-data": "Test Data",
  defects: "Defects",
  "run-center": "Run Center",
  "live-monitor": "Live Monitor",
  results: "Results",
  nfr: "NFR Specialists",
  campaigns: "Campaigns",
  dashboard: "Dashboard",
  "action-center": "Action Center",
  traceability: "Traceability",
  release: "Release Readiness",
  configs: "Configs",
};

export function V2Shell({
  activeTab,
  onSelectTab,
  activeEnv,
  mode,
  onModeChange,
  autonomousWritesEnabled,
  currentRunId,
  dashboardWindow,
  onWindowChange,
  children,
}: {
  activeTab: V2NavTab;
  onSelectTab: (tab: V2NavTab) => void;
  activeEnv?: EnvironmentProfile | null;
  mode: "hitl" | "autonomous";
  onModeChange: (m: "hitl" | "autonomous") => void;
  autonomousWritesEnabled: boolean;
  currentRunId?: string | null;
  dashboardWindow: "all" | "24h" | "7d";
  onWindowChange: (w: "all" | "24h" | "7d") => void;
  children: React.ReactNode;
}) {
  const isProd = Boolean(activeEnv?.is_prod);
  const envLabel = activeEnv ? `${activeEnv.name} (${isProd ? "prod-locked" : "sandbox"})` : "local-sandbox";

  return (
    <div className="v2-shell">
      <aside className="v2-sidebar" aria-label="QualiForge v2 navigation">
        <div className="v2-brand">
          <span>QualiForge</span>
          <span className="v2-chip primary" style={{ fontSize: 10, padding: "2px 7px" }}>v2</span>
        </div>

        {NAV_GROUPS.map((group) => (
          <div key={group.title}>
            <div className="v2-group-title">{group.title}</div>
            <ul className="v2-nav">
              {group.items.map((item) => {
                const isActive = activeTab === item.id;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => onSelectTab(item.id)}
                      aria-current={isActive ? "page" : undefined}
                      className={`v2-nav-btn${isActive ? " active" : ""}`}
                    >
                      {item.label}
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}

        <div style={{ marginTop: "auto", paddingTop: 18, borderTop: "1px solid var(--v2-line)" }}>
          <Link href="/" className="v2-btn sm" style={{ display: "block", textAlign: "center", textDecoration: "none" }}>
            ← Classic UI
          </Link>
        </div>
      </aside>

      <main className="v2-main">
        <header className="v2-topbar">
          <strong>{TAB_TITLES[activeTab]}</strong>
          <div className="v2-context">
            <span className={`v2-chip ${isProd ? "danger" : "success"}`}>
              env: {envLabel}
            </span>
            <label className="v2-chip" style={{ padding: "3px 8px" }}>
              <span>mode:</span>
              <select
                aria-label="Global Execution Mode"
                value={mode}
                onChange={(e) => onModeChange(e.target.value as "hitl" | "autonomous")}
                style={{ border: "none", background: "transparent", fontSize: 12, fontWeight: 600, color: "inherit" }}
              >
                <option value="hitl">HITL</option>
                <option value="autonomous">Autonomous</option>
              </select>
            </label>
            {mode === "autonomous" && (
              <span className={`v2-chip ${autonomousWritesEnabled ? "danger" : "blue"}`}>
                writes: {autonomousWritesEnabled ? "enabled" : "disabled"}
              </span>
            )}
            {currentRunId && (
              <button
                type="button"
                className="v2-chip primary"
                onClick={() => onSelectTab("live-monitor")}
                style={{ cursor: "pointer" }}
              >
                run: {currentRunId}
              </button>
            )}
            {activeTab === "dashboard" && (
              <select
                aria-label="Global Dashboard Window"
                value={dashboardWindow}
                onChange={(e) => onWindowChange(e.target.value as "all" | "24h" | "7d")}
                className="v2-chip"
                style={{ fontWeight: 600 }}
              >
                <option value="all">Window: All</option>
                <option value="24h">Window: 24h</option>
                <option value="7d">Window: 7d</option>
              </select>
            )}
          </div>
        </header>

        <section className="v2-content">{children}</section>
      </main>
    </div>
  );
}
