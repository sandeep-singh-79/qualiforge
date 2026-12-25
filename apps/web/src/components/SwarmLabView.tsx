"use client";
import React, { useState } from "react";
import { ApiError, apiRequest } from "./apiClient";
import { SubagentRunTrace, cardStyle, inputStyle } from "./types";

type SwarmDryRunResponse = {
  final_verdict: string;
  trace: SubagentRunTrace | null;
};

export function SwarmLabView({
  apiBase,
  latestTrace,
  onTraceUpdated,
}: {
  apiBase: string;
  latestTrace: SubagentRunTrace | null;
  onTraceUpdated: (trace: SubagentRunTrace | null) => void;
}) {
  const [taskInput, setTaskInput] = useState("Run security + performance swarm and heal failures");
  const [stage, setStage] = useState("execution");
  const [skillsInput, setSkillsInput] = useState("nfr-security-auditor,nfr-performance-k6,script-healer");
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  async function runDrySwarm() {
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const selectedSkills = skillsInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const out = await apiRequest<SwarmDryRunResponse>(`${apiBase}/api/router/dry-run`, {
        method: "POST",
        body: JSON.stringify({
          task_input: taskInput,
          stage: stage || null,
          selected_skills: selectedSkills.length > 0 ? selectedSkills : undefined,
        }),
      });
      onTraceUpdated(out.trace);
      setStatusMsg(`✓ Swarm dry-run completed (${out.final_verdict}).`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to run swarm dry-run");
    } finally {
      setBusy(false);
    }
  }

  const trace = latestTrace;

  return (
    <>
      <header style={{ marginBottom: 16 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>Swarm Lab</h1>
        <p style={{ margin: "4px 0 0", color: "#94a3b8", fontSize: 14 }}>
          Trigger peer-to-peer swarm (`/api/router/dry-run`) and inspect handoff + dedup telemetry.
        </p>
      </header>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px" }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {errorMsg}</span>
        </div>
      )}
      {statusMsg && (
        <div role="status" style={{ ...cardStyle, borderColor: "#0284c7", background: "#0c2238", padding: "12px 16px" }}>
          <span style={{ color: "#38bdf8", fontSize: 14 }}>{statusMsg}</span>
        </div>
      )}

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 17 }}>Swarm Trigger</h2>
        <div className="grid-three">
          <label style={{ fontSize: 13 }}>
            Task Input
            <input value={taskInput} onChange={(e) => setTaskInput(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            Stage
            <input value={stage} onChange={(e) => setStage(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
          <label style={{ fontSize: 13 }}>
            Selected Skills (comma-separated)
            <input value={skillsInput} onChange={(e) => setSkillsInput(e.target.value)} style={{ ...inputStyle, width: "100%", marginTop: 4 }} />
          </label>
        </div>
        <button
          onClick={() => void runDrySwarm()}
          disabled={busy}
          style={{ marginTop: 12, padding: "8px 14px", borderRadius: 8, background: "#2563eb", color: "#fff", border: "none", fontWeight: 600 }}
        >
          {busy ? "Running..." : "Run Swarm Dry-Run"}
        </button>
      </section>

      <section style={cardStyle}>
        <h2 style={{ marginTop: 0, fontSize: 17 }}>Latest Swarm Trace</h2>
        {!trace ? (
          <p style={{ color: "#94a3b8", fontSize: 13, margin: 0 }}>No swarm trace yet.</p>
        ) : (
          <>
            <div style={{ fontSize: 13, marginBottom: 10 }}>
              <strong>{trace.run_id}</strong> • verdict <strong>{trace.final_verdict}</strong> • deduped{" "}
              <strong>{trace.deduped_count ?? 0}</strong> • fallbacks <strong>{trace.fallback_count ?? 0}</strong>
            </div>
            <div style={{ display: "grid", gap: 6, marginBottom: 12 }}>
              {(trace.handoff_edges || []).map((e, idx) => (
                <div key={`${e.from_skill}-${e.to_skill}-${idx}`} style={{ fontSize: 12, padding: "6px 10px", borderRadius: 6, background: "#0b1020", border: "1px solid #1e293b" }}>
                  {e.from_skill} → {e.to_skill} ({e.topic}, hop {e.hop_depth})
                </div>
              ))}
            </div>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
              <thead>
                <tr style={{ textAlign: "left", borderBottom: "1px solid #26314f", color: "#94a3b8" }}>
                  <th style={{ padding: "6px 8px" }}>Skill</th>
                  <th style={{ padding: "6px 8px" }}>Status</th>
                  <th style={{ padding: "6px 8px" }}>Execution</th>
                  <th style={{ padding: "6px 8px" }}>Tier</th>
                </tr>
              </thead>
              <tbody>
                {trace.events.map((ev, idx) => (
                  <tr key={`${ev.skill_name}-${idx}`} style={{ borderBottom: "1px solid #1e293b" }}>
                    <td style={{ padding: "6px 8px" }}>{ev.skill_name}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.status}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.execution}</td>
                    <td style={{ padding: "6px 8px" }}>{ev.model_tier}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </section>
    </>
  );
}
