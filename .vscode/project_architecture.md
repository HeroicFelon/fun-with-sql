---
name: fun-with-sql architecture
description: Full stack architecture of the fun-with-sql Story Generator project — FastAPI + Celery + Streamlit + async SQLAlchemy
type: project
---

Story Generator web app with full clean (hexagonal) architecture.

**Stack:**
- FastAPI (async, `interface/` layer) — serve at `uvicorn interface.api:app --reload`
- Celery (`workers/`) — story generation tasks; broker/backend config via env vars
- Streamlit (`frontend/app.py`) — UI, calls FastAPI via httpx; `streamlit run frontend/app.py`
- SQLAlchemy 2.0 async (`create_async_engine` + `aiosqlite`) — `infrastructure/database.py`
- Ollama (`infrastructure/ollama_adapter.py`) — LLM adapter (sync, called only from Celery)
- SQLite for DB and local Celery broker (no extra service required)

**Celery broker strategy:** env-var driven. Local = `sqla+sqlite:///celery_broker.db`, enterprise = `redis://localhost:6379/0`. Zero code changes needed to upgrade.

**Story status flow:** `pending` → `generating` → `completed` | `failed`

**Task flow (rule 2.4):**
1. POST /stories → `CreatePendingStoryUseCase` → saves pending record → enqueues `generate_story_task.delay(story_id)` → returns story+task_id
2. Celery task → `GenerateStoryUseCase` → loads story → calls Ollama → updates DB

**Key files:**
- `config.py` — Pydantic Settings, reads `.env`
- `interface/api.py` — FastAPI app with lifespan (calls `init_db`)
- `interface/routes/stories.py` — POST/GET endpoints
- `interface/schemas.py` — Pydantic v2 request/response models
- `interface/dependencies.py` — `get_db()` + `get_story_repo()` FastAPI deps
- `workers/celery_app.py` — Celery app config
- `workers/tasks.py` — `generate_story_task`, wraps async via `asyncio.run()`
- `domain/entities.py` — `Story` dataclass with `status`, `task_id`, `content` (empty until complete)
- `infrastructure/repository.py` — `AsyncSQLiteStoryRepository` (session-injected)
- `main.py` — CLI still works via `asyncio.run()`

**Why:** User extended existing CLI app (SQLite + Ollama) with a web layer. Broker is SQLite locally for single-user mode.
