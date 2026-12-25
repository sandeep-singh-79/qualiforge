"use client";

import React, { useMemo, useState } from "react";
import { ApiError, apiRequest } from "./apiClient";
import { CodeGraphQueryData, cardStyle, inputStyle } from "./types";

export function CodeGraphInspectorPanel({
  apiBase,
  variant = "classic",
  title = "Code & Function DAG Navigator",
}: {
  apiBase: string;
  variant?: "classic" | "v2";
  title?: string;
}) {
  const [symbolInput, setSymbolInput] = useState("");
  const [maxDepth, setMaxDepth] = useState(2);
  const [refresh, setRefresh] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [result, setResult] = useState<CodeGraphQueryData | null>(null);

  const symbols = useMemo(
    () =>
      symbolInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    [symbolInput]
  );

  async function runQuery() {
    if (loading) return;
    if (symbols.length === 0) {
      setErrorMsg("Enter at least one symbol or file stem.");
      return;
    }
    setLoading(true);
    setErrorMsg("");
    try {
      const data = await apiRequest<CodeGraphQueryData>(`${apiBase}/api/code-graph/query`, {
        method: "POST",
        timeoutMs: 50000,
        body: JSON.stringify({
          symbols,
          max_depth: maxDepth,
          refresh,
          prefer_live_mcp: true,
        }),
      });
      setResult(data);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Code graph query failed.");
    } finally {
      setLoading(false);
    }
  }

  if (variant === "v2") {
    return (
      <div className="v2-card">
        <h3 className="v2-section-title">{title}</h3>
        <p className="v2-muted" style={{ marginTop: 0 }}>
          Graphify-first impacted-node expansion with cached deterministic fallback.
        </p>
        <div style={{ display: "grid", gap: 8, marginBottom: 10 }}>
          <input
            className="v2-input"
            value={symbolInput}
            onChange={(e) => setSymbolInput(e.target.value)}
            placeholder="e.g. checkout_service, apply_coupon, /api/checkout"
            aria-label="Code graph symbols"
          />
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <label style={{ fontSize: 12, color: "#64748b" }}>
              Max depth{" "}
              <input
                type="number"
                min={1}
                max={6}
                className="v2-input"
                style={{ width: 70, marginLeft: 6 }}
                value={maxDepth}
                onChange={(e) => setMaxDepth(Math.min(6, Math.max(1, Number(e.target.value) || 1)))}
              />
            </label>
            <label style={{ fontSize: 12, color: "#64748b", display: "flex", alignItems: "center", gap: 6 }}>
              <input type="checkbox" checked={refresh} onChange={(e) => setRefresh(e.target.checked)} />
              Refresh from Graphify MCP
            </label>
            <button type="button" className="v2-btn primary" onClick={() => void runQuery()} disabled={loading}>
              {loading ? "Querying..." : "Query DAG"}
            </button>
          </div>
        </div>
        {errorMsg && <div style={{ color: "var(--v2-danger)", fontSize: 12, marginBottom: 8 }}>{errorMsg}</div>}
        {result && (
          <>
            <div className="v2-muted" style={{ marginBottom: 8 }}>
              Source: <strong>{result.source}</strong> · Nodes: <strong>{result.nodes.length}</strong> · Edges:{" "}
              <strong>{result.edges.length}</strong>
            </div>
            {result.cache.refresh_warning && (
              <div style={{ color: "var(--v2-warning)", fontSize: 12, marginBottom: 8 }}>
                {result.cache.refresh_warning}
              </div>
            )}
            <table className="v2-table">
              <thead>
                <tr>
                  <th>Node</th>
                  <th>Depth</th>
                  <th>Seed</th>
                </tr>
              </thead>
              <tbody>
                {result.nodes.slice(0, 20).map((node) => (
                  <tr key={node.symbol}>
                    <td>{node.symbol}</td>
                    <td>{node.depth}</td>
                    <td>{node.is_seed ? "yes" : "no"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>
    );
  }

  return (
    <section style={cardStyle}>
      <h2 style={{ marginTop: 0, fontSize: 18 }}>{title}</h2>
      <p style={{ marginTop: 0, color: "#94a3b8", fontSize: 13 }}>
        Graphify-first impacted-node expansion with cached deterministic fallback.
      </p>
      <div style={{ display: "grid", gap: 8, marginBottom: 12 }}>
        <input
          style={inputStyle}
          value={symbolInput}
          onChange={(e) => setSymbolInput(e.target.value)}
          placeholder="e.g. checkout_service, apply_coupon, /api/checkout"
          aria-label="Code graph symbols"
        />
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <label style={{ fontSize: 12, color: "#94a3b8" }}>
            Max depth{" "}
            <input
              type="number"
              min={1}
              max={6}
              style={{ ...inputStyle, width: 72, marginLeft: 6 }}
              value={maxDepth}
              onChange={(e) => setMaxDepth(Math.min(6, Math.max(1, Number(e.target.value) || 1)))}
            />
          </label>
          <label style={{ fontSize: 12, color: "#94a3b8", display: "flex", alignItems: "center", gap: 6 }}>
            <input type="checkbox" checked={refresh} onChange={(e) => setRefresh(e.target.checked)} />
            Refresh from Graphify MCP
          </label>
          <button
            onClick={() => void runQuery()}
            disabled={loading}
            style={{
              padding: "8px 12px",
              borderRadius: 8,
              border: "1px solid #334155",
              background: "#2563eb",
              color: "#fff",
              fontSize: 12,
            }}
          >
            {loading ? "Querying..." : "Query DAG"}
          </button>
        </div>
      </div>
      {errorMsg && (
        <div role="alert" style={{ color: "#fca5a5", fontSize: 12, marginBottom: 8 }}>
          {errorMsg}
        </div>
      )}
      {result && (
        <>
          <div style={{ color: "#cbd5e1", fontSize: 12, marginBottom: 8 }}>
            Source: <strong>{result.source}</strong> · Nodes: <strong>{result.nodes.length}</strong> · Edges:{" "}
            <strong>{result.edges.length}</strong>
          </div>
          {result.cache.refresh_warning && (
            <div style={{ color: "#facc15", fontSize: 12, marginBottom: 8 }}>
              {result.cache.refresh_warning}
            </div>
          )}
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
              <thead>
                <tr>
                  <th style={{ textAlign: "left", borderBottom: "1px solid #334155", padding: "6px 4px" }}>Node</th>
                  <th style={{ textAlign: "left", borderBottom: "1px solid #334155", padding: "6px 4px" }}>Depth</th>
                  <th style={{ textAlign: "left", borderBottom: "1px solid #334155", padding: "6px 4px" }}>Seed</th>
                </tr>
              </thead>
              <tbody>
                {result.nodes.slice(0, 20).map((node) => (
                  <tr key={node.symbol}>
                    <td style={{ borderBottom: "1px solid #1e293b", padding: "6px 4px" }}>{node.symbol}</td>
                    <td style={{ borderBottom: "1px solid #1e293b", padding: "6px 4px" }}>{node.depth}</td>
                    <td style={{ borderBottom: "1px solid #1e293b", padding: "6px 4px" }}>{node.is_seed ? "yes" : "no"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

