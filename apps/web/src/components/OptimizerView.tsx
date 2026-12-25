"use client";
import React, { useEffect, useState } from "react";
import { ApiError, apiRequest } from "./apiClient";
import { OptimizerProposal, cardStyle, inputStyle } from "./types";

type ProposeResponse =
  | OptimizerProposal
  | {
      status: "skipped_below_threshold";
      reason: string;
      total_signals: number;
    };

export function OptimizerView({ apiBase }: { apiBase: string }) {
  const [minCandidates, setMinCandidates] = useState(1);
  const [proposals, setProposals] = useState<OptimizerProposal[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [decisionReason, setDecisionReason] = useState("Eval passed and aligned with policy.");
  const [busy, setBusy] = useState<"load" | "propose" | "approve" | "reject" | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  const selected = proposals.find((p) => p.id === selectedId) || proposals[0];

  async function loadProposals() {
    setBusy("load");
    setErrorMsg("");
    try {
      const list = await apiRequest<OptimizerProposal[]>(`${apiBase}/api/optimizer/proposals`);
      setProposals(list);
      if (list.length > 0) setSelectedId((prev) => prev || list[0].id);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to load optimizer proposals");
    } finally {
      setBusy(null);
    }
  }

  useEffect(() => {
    void loadProposals();
  }, []);

  async function runPropose() {
    setBusy("propose");
    setErrorMsg("");
    setStatusMsg("");
    try {
      const out = await apiRequest<ProposeResponse>(`${apiBase}/api/optimizer/propose`, {
        method: "POST",
        body: JSON.stringify({ min_candidates: minCandidates }),
      });
      if ("reason" in out) {
        setStatusMsg(`No proposal created: ${out.reason}`);
      } else {
        setStatusMsg(`✓ Proposal ${out.id} created (${out.status}).`);
      }
      await loadProposals();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to run optimizer propose");
    } finally {
      setBusy(null);
    }
  }

  async function decide(decision: "approved" | "rejected") {
    if (!selected) return;
    setBusy(decision === "approved" ? "approve" : "reject");
    setErrorMsg("");
    setStatusMsg("");
    try {
      await apiRequest(`${apiBase}/api/optimizer/proposals/${selected.id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, actor_id: "admin-ui", reason: decisionReason }),
      });
      setStatusMsg(`✓ Proposal ${selected.id} marked ${decision}.`);
      await loadProposals();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : `Failed to ${decision} proposal`);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <header style={{ marginBottom: 16 }}>
        <h1 style={{ margin: 0, fontSize: 24 }}>Optimizer Proposals</h1>
        <p style={{ margin: "4px 0 0", color: "#94a3b8", fontSize: 14 }}>
          Eval-gated self-improvement review queue (`/api/optimizer/*`) with explicit HITL approval.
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
        <h2 style={{ marginTop: 0, fontSize: 17 }}>Run Proposal Generation</h2>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <label style={{ fontSize: 13 }}>
            Min Candidates
            <input
              type="number"
              min={1}
              value={minCandidates}
              onChange={(e) => setMinCandidates(Math.max(1, Number(e.target.value) || 1))}
              style={{ ...inputStyle, marginLeft: 8, width: 90 }}
            />
          </label>
          <button onClick={() => void runPropose()} disabled={busy !== null} style={{ padding: "8px 14px", borderRadius: 8, background: "#2563eb", color: "#fff", border: "none", fontWeight: 600 }}>
            {busy === "propose" ? "Running..." : "Run Optimizer Propose"}
          </button>
          <button onClick={() => void loadProposals()} disabled={busy !== null} style={{ padding: "8px 14px", borderRadius: 8, background: "#1e293b", color: "#e2e8f0", border: "1px solid #334155" }}>
            {busy === "load" ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </section>

      <div className="grid-two">
        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 17 }}>Proposal Queue ({proposals.length})</h2>
          {proposals.length === 0 ? (
            <p style={{ color: "#94a3b8", fontSize: 13, margin: 0 }}>No proposals yet.</p>
          ) : (
            proposals.map((p) => (
              <button
                key={p.id}
                onClick={() => setSelectedId(p.id)}
                style={{
                  width: "100%",
                  textAlign: "left",
                  padding: "10px 12px",
                  marginBottom: 8,
                  borderRadius: 8,
                  border: selected?.id === p.id ? "1px solid #38bdf8" : "1px solid #1e293b",
                  background: "#0b1020",
                  color: "#e2e8f0",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <strong>{p.id}</strong>
                  <span>{p.status}</span>
                </div>
                <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>
                  gate={String(p.eval_report?.gate_passed ?? false)} • mutation={p.eval_report?.mutation_kill_rate ?? "n/a"}
                </div>
              </button>
            ))
          )}
        </section>

        <section style={cardStyle}>
          <h2 style={{ marginTop: 0, fontSize: 17 }}>Proposal Detail</h2>
          {!selected ? (
            <p style={{ color: "#94a3b8", fontSize: 13, margin: 0 }}>Select a proposal.</p>
          ) : (
            <>
              <div style={{ fontSize: 13, marginBottom: 10 }}>
                <strong>{selected.id}</strong> • {selected.status} • target {selected.target_file}
              </div>
              <div style={{ display: "grid", gap: 6, marginBottom: 12, fontSize: 12 }}>
                <div>routing_accuracy: {selected.eval_report?.routing_accuracy ?? "n/a"}</div>
                <div>guardrail_pass_rate: {selected.eval_report?.guardrail_pass_rate ?? "n/a"}</div>
                <div>mutation_kill_rate: {selected.eval_report?.mutation_kill_rate ?? "n/a"}</div>
              </div>
              <textarea readOnly value={selected.diff_text} rows={10} style={{ ...inputStyle, width: "100%", fontFamily: "monospace", fontSize: 11, marginBottom: 10 }} />
              <input value={decisionReason} onChange={(e) => setDecisionReason(e.target.value)} style={{ ...inputStyle, width: "100%", marginBottom: 10 }} />
              <div style={{ display: "flex", gap: 8 }}>
                <button onClick={() => void decide("rejected")} disabled={busy !== null} style={{ padding: "8px 12px", borderRadius: 6, background: "#7f1d1d", color: "#fecaca", border: "none" }}>
                  {busy === "reject" ? "Rejecting..." : "Reject"}
                </button>
                <button onClick={() => void decide("approved")} disabled={busy !== null} style={{ padding: "8px 12px", borderRadius: 6, background: "#2563eb", color: "#fff", border: "none", fontWeight: 600 }}>
                  {busy === "approve" ? "Approving..." : "Approve"}
                </button>
              </div>
            </>
          )}
        </section>
      </div>
    </>
  );
}
