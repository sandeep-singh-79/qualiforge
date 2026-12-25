"use client";
import React, { useState } from "react";
import { TdmFixture, TdmPersona } from "../TestDataView";
import { EnvironmentProfile, JiraIssue } from "../types";

export function V2TestDataView({
  issues,
  environments,
  fixtures,
  personas,
  loading,
  errorMsg,
  resetStatus,
  onGenerateFixtures,
  onResetTarget,
}: {
  issues: JiraIssue[];
  environments: EnvironmentProfile[];
  fixtures: TdmFixture[];
  personas: TdmPersona[];
  loading: boolean;
  errorMsg?: string;
  resetStatus?: string;
  onGenerateFixtures: (jiraKey: string) => Promise<void> | void;
  onResetTarget: (envName: string) => Promise<void> | void;
}) {
  const [selectedKey, setSelectedKey] = useState(issues[0]?.key || "SHOP-101");
  const [selectedEnv, setSelectedEnv] = useState(environments[0]?.name || "local-sandbox");
  const [busy, setBusy] = useState(false);

  const maskedCount = fixtures.filter((f) => f.pii_masked).length;
  const maskedPct = fixtures.length > 0 ? Math.round((maskedCount / fixtures.length) * 100) : 100;

  return (
    <>
      <div className="v2-header">
        <div>
          <h1>Datasets &amp; Synthetic Packs</h1>
          <div className="v2-muted">Test Data Management (TDM) — requirement fixtures, auth personas, and PII-safe target reset</div>
        </div>
        <div className="v2-actions">
          <select aria-label="TDM Target Env" className="v2-input" value={selectedEnv} onChange={(e) => setSelectedEnv(e.target.value)}>
            {environments.map((env) => (
              <option key={env.name} value={env.name}>{env.name}</option>
            ))}
          </select>
          <button
            type="button"
            className="v2-btn"
            disabled={busy || loading}
            onClick={async () => {
              setBusy(true);
              try {
                await onResetTarget(selectedEnv);
              } finally {
                setBusy(false);
              }
            }}
          >
            Reset Target
          </button>
          <select aria-label="TDM Story Key" className="v2-input" value={selectedKey} onChange={(e) => setSelectedKey(e.target.value)}>
            {issues.map((i) => (
              <option key={i.key} value={i.key}>{i.key}</option>
            ))}
          </select>
          <button
            type="button"
            className="v2-btn primary"
            disabled={busy || loading}
            onClick={async () => {
              setBusy(true);
              try {
                await onGenerateFixtures(selectedKey);
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? "Generating..." : "Generate Synthetic Pack"}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="v2-card" role="alert" style={{ marginBottom: 14, borderColor: "#fecaca", background: "#fef2f2" }}>
          <span style={{ color: "var(--v2-danger)", fontSize: 13 }}>{errorMsg}</span>
        </div>
      )}

      {resetStatus && (
        <div className="v2-card" style={{ marginBottom: 14, borderColor: "#b7ead2", background: "#edfbf4" }}>
          <span style={{ color: "var(--v2-success)", fontSize: 13 }}>✓ {resetStatus}</span>
        </div>
      )}

      <div className="v2-kpi-grid" style={{ gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
        <div className="v2-card">
          <div className="v2-kpi-label">Total Fixtures</div>
          <div className="v2-kpi-value">{fixtures.length}</div>
        </div>
        <div className="v2-card">
          <div className="v2-kpi-label">Auth Personas</div>
          <div className="v2-kpi-value">{personas.length}</div>
        </div>
        <div className="v2-card">
          <div className="v2-kpi-label">Masked PII</div>
          <div className="v2-kpi-value">{maskedPct}%</div>
        </div>
      </div>

      <div className="v2-grid-2">
        <div className="v2-card">
          <h3 className="v2-section-title">Requirement &amp; Test Case Fixtures ({fixtures.length})</h3>
          {fixtures.length === 0 ? (
            <p className="v2-muted">No fixtures generated yet. Select a story and click Generate Synthetic Pack.</p>
          ) : (
            <table className="v2-table">
              <thead>
                <tr>
                  <th>Story</th>
                  <th>Scenario</th>
                  <th>Persona</th>
                  <th>State</th>
                </tr>
              </thead>
              <tbody>
                {fixtures.slice(0, 15).map((f) => (
                  <tr key={f.fixture_id}>
                    <td><strong>{f.jira_key}</strong></td>
                    <td>{f.scenario}</td>
                    <td><code>{f.persona_role}</code></td>
                    <td>
                      <span className={`v2-status ${f.pii_masked ? "green" : "orange"}`}>
                        {f.pii_masked ? "pii-masked" : "raw"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="v2-card">
          <h3 className="v2-section-title">Multi-Role Auth Fixture Pool ({personas.length})</h3>
          {personas.length === 0 ? (
            <p className="v2-muted">No auth personas seeded yet.</p>
          ) : (
            <ul className="v2-list">
              {personas.map((p) => (
                <li key={p.role}>
                  <div>
                    <strong>{p.role}</strong>
                    <div className="v2-muted">{p.masked_email} • {p.scope}</div>
                  </div>
                  <span className={`v2-status ${p.token_ready ? "green" : "orange"}`}>
                    {p.token_ready ? "ready" : "pending"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
