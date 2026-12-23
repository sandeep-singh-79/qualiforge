# Sandbox Target App (`sandbox-target/`)

- **Purpose:** Local FastAPI + HTML/JS checkout & auth app with **toggleable mutation bugs** (`BUG_*` flags) for mutation evals.
- **Invariant:** With all `BUG_*` flags `false` (default), all baseline functional & contract tests must pass 100%.
- **Isolation:** Never hardcode production secrets; use disposable SQLite DBs seeded via `sandbox-target/seed.py`.
