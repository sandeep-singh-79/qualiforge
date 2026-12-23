"use client";
import React, { useState } from "react";
import { EnvironmentProfile, JiraIssue, cardStyle } from "./types";

export type TdmFixture = {
  fixture_id: string;
  jira_key: string;
  test_case_id?: string | null;
  scenario: string;
  persona_role: string;
  pii_masked: boolean;
  payload: Record<string, unknown>;
};

export type TdmPersona = {
  role: string;
  masked_email: string;
  scope: string;
  token_ready: boolean;
  pii_masked: boolean;
};

export function TestDataView({
  issues,
  environments,
  fixtures,
  personas,
  onGenerateFixtures,
  onResetTarget,
  resetStatus,
  loading = false,
  errorMsg,
}: {
  issues: JiraIssue[];
  environments: EnvironmentProfile[];
  fixtures: TdmFixture[];
  personas: TdmPersona[];
  onGenerateFixtures: (jiraKey: string) => void;
  onResetTarget: (envName: string) => void;
  resetStatus: string | null;
  loading?: boolean;
  errorMsg?: string;
}) {
  const [selectedKey, setSelectedKey] = useState<string>(issues[0]?.key || "SHOP-101");
  const [selectedEnv, setSelectedEnv] = useState<string>(environments[0]?.name || "local-sandbox");

  return (
    <>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Test Data Management (TDM)</h1>
          <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: 14 }}>
            Synthetic/boundary fixtures per Requirement &amp; Test Case, multi-role auth pools, PII masking, and pre-run seed/reset hooks
          </p>
        </div>
      </header>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px" }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {errorMsg}</span>
        </div>
      )}

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 17 }}>Fixture Generator &amp; Pre-Run Seed/Reset</h2>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          <select
            aria-label="Select requirement for TDM"
            value={selectedKey}
            onChange={(e) => setSelectedKey(e.target.value)}
            style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid #334155", background: "#0b1020", color: "#e2e8f0", fontSize: 13 }}
          >
            {issues.map((i) => (
              <option key={i.key} value={i.key}>{i.key}: {i.summary}</option>
            ))}
          </select>
          <button
            onClick={() => onGenerateFixtures(selectedKey)}
            disabled={loading}
            style={{ padding: "8px 14px", borderRadius: 8, background: "#2563eb", color: "#fff", border: "none", fontWeight: 600, fontSize: 13 }}
          >
            Generate Synthetic Fixtures
          </button>

          <select
            aria-label="Select target environment for TDM reset"
            value={selectedEnv}
            onChange={(e) => setSelectedEnv(e.target.value)}
            style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid #334155", background: "#0b1020", color: "#e2e8f0", fontSize: 13 }}
          >
            {environments.map((e) => (
              <option key={e.name} value={e.name}>{e.name} ({e.base_url})</option>
            ))}
          </select>
          <button
            onClick={() => onResetTarget(selectedEnv)}
            disabled={loading}
            style={{ padding: "8px 14px", borderRadius: 8, background: "#22c55e", color: "#052e16", border: "none", fontWeight: 700, fontSize: 13 }}
          >
            1-Click Seed / Reset Target
          </button>
        </div>
        {resetStatus && (
          <div role="status" style={{ marginTop: 10, fontSize: 13, color: "#4ade80" }}>
            ✓ {resetStatus}
          </div>
        )}
      </section>

      <div className="grid-two">
        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 17 }}>Multi-Role Auth Fixture Pool ({personas.length})</h2>
          <div style={{ display: "grid", gap: 8 }}>
            {personas.map((p) => (
              <div key={p.role} style={{ padding: 10, borderRadius: 8, background: "#0b1020", border: "1px solid #1e293b", fontSize: 13 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <strong>{p.role.toUpperCase()}</strong>
                  <span style={{ color: p.pii_masked ? "#4ade80" : "#f87171", fontSize: 12 }}>
                    {p.pii_masked ? "PII Masked" : "Unmasked"}
                  </span>
                </div>
                <div style={{ color: "#94a3b8", fontSize: 12, marginTop: 4 }}>
                  Email: {p.masked_email} • Scope: {p.scope} • Token: {p.token_ready ? "Ready" : "None"}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 17 }}>Requirement &amp; Test Case Fixtures ({fixtures.length})</h2>
          {fixtures.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>Click Generate Synthetic Fixtures to create seeded payloads.</p>
          ) : (
            <div style={{ display: "grid", gap: 8 }}>
              {fixtures.map((f) => (
                <div key={f.fixture_id} style={{ padding: 10, borderRadius: 8, background: "#0b1020", border: "1px solid #1e293b", fontSize: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <strong>{f.jira_key} • {f.fixture_id}</strong>
                    <span style={{ color: "#38bdf8" }}>Role: {f.persona_role}</span>
                  </div>
                  <div style={{ color: "#cbd5e1", marginTop: 4 }}>{f.scenario}</div>
                  <pre style={{ margin: "6px 0 0", fontSize: 11, color: "#94a3b8", whiteSpace: "pre-wrap" }}>
                    {JSON.stringify(f.payload)}
                  </pre>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  );
}
