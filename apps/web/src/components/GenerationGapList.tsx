"use client";
import React from "react";
import { GenerationGap } from "./types";

export function GenerationGapList({ gaps, status }: { gaps: GenerationGap[]; status?: string }) {
  if (status === "needs_po_clarification") {
    return (
      <p role="status" style={{ fontSize: 13, color: "#94a3b8", margin: "0 0 12px" }}>
        Generation did not run: the story has no criteria and needs PO clarification.
      </p>
    );
  }
  if (gaps.length === 0) return null;
  return (
    <section
      aria-label="Generation gaps"
      style={{ padding: 12, marginBottom: 14, background: "#fffbeb", border: "1px solid #f59e0b", borderRadius: 8, color: "#1f2937" }}
    >
      <h3 style={{ fontSize: 15, margin: "0 0 8px" }}>Generation gaps ({gaps.length})</h3>
      <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
        {gaps.map((gap, idx) => (
          <li key={`${gap.ac_id}-${gap.check_type}-${idx}`} tabIndex={0} style={{ marginBottom: 6 }}>
            <code>{gap.ac_id}</code> {gap.check_type === "sql" ? "DB check" : "Test script"} for {gap.title}:{" "}
            <strong>{gap.reason}</strong>
          </li>
        ))}
      </ul>
    </section>
  );
}
