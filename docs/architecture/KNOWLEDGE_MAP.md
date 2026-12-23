# Knowledge Graph / Mind-Map — Agentic QA Pipeline

> Visual map of the entire [PLAN.md](file:///Users/sandeep/Projects/agentic-qa-pipeline/PLAN.md) across **UX**, **Core Pipeline**, **Memory & TDM**, **Security & Evals**, **Multi-Harness Skills**, and **v1 → v2 Evolution**.

```mermaid
flowchart LR
    Root["Agentic QA Pipeline (Deeper, Not Broader)"]

    %% 1. Entry & UX
    Root --> UX["1. User Experience (Non-Tester + SDET)"]
    UX --> Setup["First-Time Setup (Provider, Allowlist, ego-lite SSO, Init)"]
    UX --> Wizard["4-Step Web UI (Next.js + Tailwind + shadcn/ui)"]
    UX --> CLI["qa-pipe CLI & CI/CD (PR Impact, JUnit/SARIF, ChatOps)"]
    UX --> Modes["Execution Modes v1.5 (HITL-Guided vs Autonomous)"]

    %% 2. Closed-Loop STLC Core
    Root --> Core["2. Closed-Loop STLC Pipeline (LangGraph + PydanticAI)"]
    Core --> S0["Stage 0: Entry Gate (INVEST >= 9/12 + 100% Unit Pass)"]
    S0 -->|"Fail INVEST"| PO["PO Clarification (Delivered-Story Refs + Webhook Re-Ingest)"]
    Core --> S1["Stage 1: AmbiguityAuditor (Citations + Dedup)"]
    Core --> S2["Stage 2: RiskTestPlan (Likelihood x Impact -> P0/P1/P2)"]
    Core --> S3["Stage 3: TestGenerator (Playwright UI + API + axe-core a11y)"]
    Core --> S4["Stage 4: Triage & RCA (rca-clustering -> DefectDraft + HITL)"]
    Core --> Steer["6 HumanSteeringEvent Checkpoints (Inject Stories, Edge Cases, Waivers)"]

    %% 3. Execution, Browser & TDM
    Root --> Exec["3. Grounded Execution & TDM"]
    Exec --> Ego["ego-lite Browser (Auth Handoff + ARIA/HAR CaptureBundle)"]
    Exec --> PW["Playwright Runner (git worktree + tsc/eslint + 5/5 Flake Gate)"]
    Exec --> TDM["TDM Engine (Polyfactory + SQLite Snapshot Copy + Clock Control)"]

    %% 4. State, Memory & Grounding
    Root --> Data["4. State, Memory & Grounding"]
    Data --> BB["SQLite Blackboard (WAL + FTS5 + OCC Version/Leases -> v2 Postgres)"]
    Data --> Mem["4-Tier Memory (Working, Episodic, Hash-Semantic, Git Procedural)"]
    Data --> CodeCtx["Code Grounding (Tree-sitter + OpenAPI -> v1.5 Graphify MCP)"]

    %% 5. Security & Guardrails
    Root --> Sec["5. Security, Safety & Guardrails"]
    Sec --> Allow["Target URL Allowlist + Outbound Notification Sinks"]
    Sec --> Inj["Prompt Injection Defense (untrusted_data tags + Secret-Free Runners)"]
    Sec --> Enc["Encryption at Rest (Keychain/Vault, AES-GCM storageState, Presidio DLP)"]

    %% 6. Evals & Self-Improvement
    Root --> Eval["6. Evals & Self-Improvement"]
    Eval --> T1["Tier 1 MVP Evals (Mutation Kill >= 80%, 5/5 Flake, 0 PII Leaks)"]
    Eval --> T2["Stage 5 Release Gate (Go / Conditional-Go Waiver / No-Go)"]
    Eval --> V2X["v2.x Self-Improvement (Offline Optimizer -> Shadow Eval -> Skill PR)"]

    %% 7. Multi-Harness & v2 Swarm
    Root --> Har["7. Multi-Harness & v2 Swarm"]
    Har --> SSOT["Single Source of Truth (skills/ + Scoped AGENTS.md + Symlinks + MCP)"]
    Har --> Swarm["v2 Async Swarm (Blackboard + Arbiter + Sec/Perf k6/Visual Workers)"]
```
