# High-Level Design (HLD) — Agentic QA Pipeline

> **Version:** v1 (Local-First MVP) → v2 (Multi-Agent Swarm)  
> **Companion Docs:** [PLAN.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/PLAN.md) | [LLD.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/docs/architecture/LLD.md)

---

## 1. System Context & Component Architecture

```mermaid
flowchart TD
    User["Non-Tester / SDET (Web UI or qa-pipe CLI)"] --> UI["Next.js Web UI (4-Step Wizard + Setup + HITL Queue)"]
    User --> CLI["qa-pipe CLI / CI/CD (GitHub Actions / GitLab)"]
    UI --> API["FastAPI Backend + SSE Stream"]
    CLI --> API

    API --> Orch["LangGraph Orchestrator (v1) / Swarm Bus (v2)"]
    Orch --> Skills["openai/skills Bundles (SKILL.md + scripts/)"]
    Orch --> LLM["LiteLLM / PydanticAI Router (Per-Skill + Fallbacks)"]

    Orch --> BB["SQLite Blackboard (WAL + FTS5 + SqliteSaver)"]
    Orch --> Know["knowledge/*.md (Git-Versioned Conventions)"]
    Orch --> Art["artifacts/<run_id>/ (Write-Once Traces, HARs, Screenshots)"]

    Orch --> Conn["Connectors (Jira, Confluence, GitHub, TestRail/Xray, Graphify MCP)"]
    Orch --> TDM["TDM Engine (Polyfactory + DB Snapshot Copy + Presidio DLP)"]
    Orch --> Ego["ego-lite (Auth Handoff + Exploratory ARIA/HAR Capture)"]
    Orch --> Runner["Sandboxed Runners (git worktree + Playwright 5/5 + pytest + axe-core)"]

    Ego --> Target["Target App (sandbox-target or Allowlisted Staging)"]
    Runner --> Target
```

---

## 2. Trust & Security Boundaries

1. **Target Allowlist Boundary:**
   * All mutating API tests (`POST/PUT/DELETE`) and v2 security fuzzers are hard-blocked unless the target URL matches an explicit `localhost` / `*.staging.*` / `*.preview.*` allowlist.
2. **DLP & PII Scrubbing Boundary:**
   * Every HAR file, DB snapshot, DOM snapshot, and execution log passes through secret-regex + Presidio DLP scrubbers *before* entering any LLM prompt or being persisted to `artifacts/<run_id>/`.
3. **Encryption at Rest Boundary:**
   * **API/Integration Keys:** OS Keychain (`keyring`) / `.env` in v1; KMS / Vault in v2.
   * **`ego-lite` `storageState`:** AES-256-GCM / Fernet encrypted on disk, decrypted in memory only when spawning browser contexts, with strict TTL expiry.
   * **Database:** SQLite WAL (with optional SQLCipher AES-256) in v1; KMS-encrypted Postgres in v2.
4. **External Mutation Boundary (HITL Gate):**
   * Agents **never** write directly to Jira, Confluence, TestRail/Xray, or `main` Git branches. All external mutations sit behind an explicit HITL Approval Queue with idempotency keys and semantic deduplication.
5. **Prompt Injection & Runner Sandbox Boundary:**
   * All untrusted inputs (Jira, Confluence, PR diffs, DOM/ARIA, HTTP logs) are delimited in `<untrusted_data>` tags with HTML comments, invisible Unicode, and hidden DOM nodes stripped.
   * Orchestrator secrets (LLM/Jira/encryption keys) are **never** mounted into `git worktree` / Docker test runners, which run under strict egress allowlists and deterministic Python policy enforcement.

---

## 3. End-to-End Execution Flow (v1 Core Vertical)

```mermaid
sequenceDiagram
    actor U as User (UI / CLI)
    participant API as FastAPI + LangGraph
    participant Conn as Jira / Confluence / Code
    participant Ego as ego-lite Browser
    participant TDM as TDM + DLP
    participant Run as Worktree + Playwright / pytest
    participant BB as SQLite Blackboard

    U->>API: Submit Jira Key (or PR diff)
    API->>Conn: Fetch raw ADF, comments, OpenAPI & git diff
    API->>BB: Store Requirement + Content Hashes

    Note over API: Step 1: Ambiguity & Impact Gate
    API->>API: AmbiguityAuditor (citations + dedup)
    alt Spec Gaps Found
        API-->>U: Surface plain-English questions (HITL)
        U->>Conn: 1-click Post Questions to Jira
    end

    Note over API: Step 2: Grounded Capture & TDM (+ Optional Steering)
    U-->>API: Optional: Steer RiskTestPlan (extra story IDs / persona / flags)
    API->>Ego: Request auth / exploratory capture
    U-->>Ego: Sign in (if SSO/2FA needed)
    Ego->>TDM: Emit CaptureBundle (storageState + ARIA + HAR)
    TDM->>TDM: Scrub PII + copy isolated DB snapshot

    Note over API: Step 3: Generate & Verify (5/5 Gate)
    API->>Run: Generate TS Playwright / pytest in git worktree
    U-->>API: Optional: Request extra edge cases (delta-only)
    Run->>Run: AST/Lint check + 5/5 random-order runs + axe-core + Web Vitals
    Run->>BB: Save Run metrics, flake score, artifact_dir

    Note over API: Step 4: RCA, Non-Blocking HITL Sync & Release Gate
    API->>API: Triage + rca-clustering
    API-->>U: Present TestProposals & DefectDrafts with evidence
    U->>API: Approve / Steer / Reject (with 1-click reason tag)
    API->>Conn: Idempotent sync to Jira & TestRail/Xray
```

---

## 4. Evolution Path: v1 Orchestrator → Pre-2.3a Skill Router → v2 Swarm

```mermaid
flowchart LR
    subgraph V1["v1/v1.5: Sequential LangGraph + Pre-2.1/2.1"]
        A1["AmbiguityAuditor"] --> I1["ImpactDedup"] --> RP1["RiskTestPlan"] --> EX1["ExploreSite"] --> G1["TestGenerator"] --> R1["5/5 Runner + NFRs"] --> T1["Triage & HITL"]
    end

    subgraph Pre23["Pre-2.3a: Skill-to-Subagent Router (Implemented)"]
        P["Planner / Deterministic Pre-Router"] -->|"LangGraph Send (<=3 parallel)"| SW["Stateless skill_subagent_worker"]
        SW -->|"ArtifactRef + QAWorkerReport"| Syn["Synthesizer + Bounded Confidence Loop"]
    end

    subgraph V2["v2.3a: Event-Driven Specialist Swarm"]
        Bus["Typed Blackboard + Event Bus"]
        W1["Functional UI/API Worker"] <--> Bus
        W2["Security Worker (IDOR/Fuzz)"] <--> Bus
        W3["Performance Worker (k6/Vitals)"] <--> Bus
        W4["Usability / a11y Worker"] <--> Bus
        Bus --> Arb["Deterministic Arbiter & Dedup Gate"]
        Arb --> HITL["Non-Blocking HITL Queue"]
    end

    V1 --> Pre23
    Pre23 -. "Same SKILL.md, ArtifactRef & Pydantic Contracts" .-> V2
```

* **Why no rewrite is needed:**
  1. Every v1 skill reads/writes **Blackboard entities** (`Requirement`, `Test`, `Run`, `Defect`, `EnvironmentRow`, `NfrReportRow`) with Optimistic Concurrency Control (`version` + `lease_owner`), rather than relying on LangGraph's internal message history.
  2. **Pre-2.3a (`packages/agents/skill_router.py`, `skill_graph.py`)** bridges sequential `graph.py` and the full v2.3a Swarm by turning `skills/*/SKILL.md` (`execution: fork | inline`, `model_tier: fast | reasoning`, `can_handoff_to`) into isolated LangGraph `Send` subagents with least-privilege `allowed-tools` and `ArtifactRef` pointer handovers. Moving to v2.3a only swaps `Send` hub-and-spoke routing for `Command(goto=...)` peer handoffs + Event Bus.
