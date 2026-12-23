"use client";
import React, { useState } from "react";
import { ApiError, apiRequest } from "./apiClient";
import { CampaignDefinitionItem, ReleaseReport, cardStyle, inputStyle } from "./types";

export function ReleaseView({
  apiBase,
  releaseVersion,
  setReleaseVersion,
  releaseReport,
  setReleaseReport,
  campaigns = [],
}: {
  apiBase: string;
  releaseVersion: string;
  setReleaseVersion: (v: string) => void;
  releaseReport: ReleaseReport | null;
  setReleaseReport: (r: ReleaseReport) => void;
  campaigns?: CampaignDefinitionItem[];
}) {
  const [waiverTargetId, setWaiverTargetId] = useState("");
  const [waiverRationale, setWaiverRationale] = useState("");
  const [busy, setBusy] = useState<"refresh" | "waiver" | "publish" | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  async function refreshGate() {
    setBusy("refresh");
    setErrorMsg("");
    try {
      const updated = await apiRequest<ReleaseReport>(
        `${apiBase}/api/release/check?version=${encodeURIComponent(releaseVersion)}`
      );
      setReleaseReport(updated);
      setStatusMsg(`✓ Release gate refreshed for ${releaseVersion}.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to refresh release gate");
    } finally {
      setBusy(null);
    }
  }

  async function signWaiver() {
    if (!waiverTargetId.trim() || !waiverRationale.trim()) {
      setErrorMsg("Enter both Defect/Violation ID and Rationale before signing a waiver.");
      return;
    }
    setBusy("waiver");
    setErrorMsg("");
    setStatusMsg("");
    try {
      await apiRequest(`${apiBase}/api/release/waivers`, {
        method: "POST",
        body: JSON.stringify({
          waiver_id: `w-${Date.now()}`,
          release_version: releaseVersion,
          defect_or_violation_id: waiverTargetId.trim(),
          rationale: waiverRationale.trim(),
          target_fix_version: `${releaseVersion}.1`,
          approved_by: "release-lead",
        }),
      });
      const updated = await apiRequest<ReleaseReport>(
        `${apiBase}/api/release/check?version=${encodeURIComponent(releaseVersion)}`
      );
      setReleaseReport(updated);
      setWaiverTargetId("");
      setWaiverRationale("");
      setStatusMsg("✓ Release waiver signed and gate re-evaluated.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to sign release waiver");
    } finally {
      setBusy(null);
    }
  }

  async function publishBriefing(channels: string[]) {
    setBusy("publish");
    setErrorMsg("");
    try {
      const res = await apiRequest<{ channels: Array<{ channel: string; status: string }> }>(`${apiBase}/api/release/publish`, {
        method: "POST",
        body: JSON.stringify({ version: releaseVersion, channels }),
      });
      setStatusMsg(`✓ Briefing published: ${res.channels.map((c) => `${c.channel}=${c.status}`).join(", ")}`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to publish release briefing");
    } finally {
      setBusy(null);
    }
  }

  const decisionBadge =
    releaseReport?.decision === "Go"
      ? "✓ Go"
      : releaseReport?.decision === "Conditional-Go"
        ? "! Conditional-Go"
        : "✕ No-Go";

  return (
    <>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Release Readiness (Go / No-Go)</h1>
          <p style={{ margin: "4px 0 0", color: "#94a3b8", fontSize: 14 }}>
            Stage 5 Quality Gate • Risk Coverage, Flakes, NFRs & Signed Waivers
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <input aria-label="Release Version" value={releaseVersion} onChange={(e) => setReleaseVersion(e.target.value)} style={{ ...inputStyle, width: 110 }} />
          <button
            onClick={refreshGate}
            disabled={busy !== null}
            aria-busy={busy === "refresh"}
            style={{ padding: "8px 14px", borderRadius: 8, background: "#2563eb", color: "#fff", border: "none" }}
          >
            {busy === "refresh" ? "Checking..." : "Refresh Gate"}
          </button>
          <button
            onClick={() => void publishBriefing(["confluence", "slack", "teams"])}
            disabled={busy !== null}
            aria-busy={busy === "publish"}
            style={{ padding: "8px 14px", borderRadius: 8, background: "#1e293b", color: "#e2e8f0", border: "1px solid #334155" }}
          >
            {busy === "publish" ? "Publishing..." : "Publish Briefing"}
          </button>
        </div>
      </header>

      {errorMsg && (
        <div role="alert" style={{ ...cardStyle, borderColor: "#ef4444", background: "#261217", padding: "12px 16px" }}>
          <span style={{ color: "#fca5a5", fontSize: 14 }}>✕ {errorMsg}</span>
        </div>
      )}
      {statusMsg && (
        <div role="status" aria-live="polite" style={{ ...cardStyle, borderColor: "#0284c7", background: "#0c2238", padding: "12px 16px" }}>
          <span style={{ color: "#38bdf8", fontSize: 14 }}>{statusMsg}</span>
        </div>
      )}

      {releaseReport && (
        <>
          <section style={{ ...cardStyle, borderColor: releaseReport.decision === "Go" ? "#22c55e" : releaseReport.decision === "Conditional-Go" ? "#facc15" : "#ef4444" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <h2 style={{ margin: 0, fontSize: 20 }}>Decision: {decisionBadge}</h2>
              <span style={{ color: "#94a3b8", fontSize: 13 }}>Release {releaseReport.release_version}</span>
            </div>
            <div className="grid-four" style={{ marginTop: 14 }}>
              <div style={{ padding: 10, background: "#0b1020", borderRadius: 8 }}>
                <div style={{ fontSize: 11, color: "#94a3b8" }}>P0 Coverage</div>
                <div style={{ fontSize: 18, fontWeight: 700 }}>{releaseReport.p0_coverage_pct}%</div>
              </div>
              <div style={{ padding: 10, background: "#0b1020", borderRadius: 8 }}>
                <div style={{ fontSize: 11, color: "#94a3b8" }}>P0 Pass Rate</div>
                <div style={{ fontSize: 18, fontWeight: 700 }}>{releaseReport.p0_pass_rate}%</div>
              </div>
              <div style={{ padding: 10, background: "#0b1020", borderRadius: 8 }}>
                <div style={{ fontSize: 11, color: "#94a3b8" }}>Open Defects (P0/P1)</div>
                <div style={{ fontSize: 18, fontWeight: 700 }}>{releaseReport.open_p0_defects} / {releaseReport.open_p1_defects}</div>
              </div>
              <div style={{ padding: 10, background: "#0b1020", borderRadius: 8 }}>
                <div style={{ fontSize: 11, color: "#94a3b8" }}>Stale P0 / a11y</div>
                <div style={{ fontSize: 18, fontWeight: 700 }}>{releaseReport.stale_p0_tests} / {releaseReport.a11y_p0_violations}</div>
              </div>
            </div>
            {releaseReport.blockers.length > 0 && (
              <div style={{ marginTop: 12, color: "#f87171", fontSize: 13 }}>
                ✕ Blockers: {releaseReport.blockers.join(" • ")}
              </div>
            )}
          </section>
          <section style={cardStyle}>
            <h3 style={{ marginTop: 0, fontSize: 16 }}>Sign Auditable Release Waiver (Release Lead / Admin)</h3>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <input aria-label="Defect or Violation ID" placeholder="Defect / Violation ID" value={waiverTargetId} onChange={(e) => setWaiverTargetId(e.target.value)} style={{ ...inputStyle, flex: 1, minWidth: 160 }} />
              <input aria-label="Waiver Rationale" placeholder="Rationale & target fix version" value={waiverRationale} onChange={(e) => setWaiverRationale(e.target.value)} style={{ ...inputStyle, flex: 2, minWidth: 220 }} />
              <button
                onClick={signWaiver}
                disabled={busy !== null}
                aria-busy={busy === "waiver"}
                style={{ padding: "8px 14px", borderRadius: 6, background: "#facc15", color: "#422006", fontWeight: 700, border: "none" }}
              >
                {busy === "waiver" ? "Signing..." : "Sign Waiver"}
              </button>
            </div>
          </section>

          {campaigns.length > 0 && (
            <section style={cardStyle}>
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Regression Campaign Verdicts ({campaigns.length})</h2>
              <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
                {campaigns.map((c) => (
                  <div key={c.id} style={{ display: "flex", justifyContent: "space-between", padding: "6px 10px", background: "#0b1020", border: "1px solid #1e293b", borderRadius: 6 }}>
                    <span><strong>{c.name}</strong> ({c.risk_scope})</span>
                    <span style={{ color: c.latest_run?.verdict === "go" ? "#4ade80" : c.latest_run?.verdict === "conditional" ? "#facc15" : "#94a3b8" }}>
                      {c.latest_run ? `${c.latest_run.verdict.toUpperCase()} (${c.latest_run.summary.pass_rate_pct ?? 100}% pass)` : "No runs yet"}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </>
  );
}
