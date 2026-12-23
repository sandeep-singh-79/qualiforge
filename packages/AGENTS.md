# Python Packages & API (`packages/` + `apps/api/`)

- **Runtime:** Python 3.12 (`pyproject.toml`), FastAPI, SQLModel (SQLite WAL), Pydantic v2.
- **Contracts:** All cross-agent/skill payloads must use typed Pydantic models in `packages/core/contracts.py`.
- **Concurrency:** Use Optimistic Concurrency Control (`version` + `lease_owner`) on Blackboard updates; write artifacts strictly under `artifacts/<run_id>/`.
- **Tests:** Run `pytest` from repo root via `.venv/bin/pytest`.
