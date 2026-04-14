# Story Generator + OSINT Intelligence Lab

A local AI story generation app **and** a Python-first OSINT / research-intelligence platform, both built on the same clean hexagonal architecture.

**Story Generator**: Submit a story prompt through the web UI; the API saves a pending record and hands off generation to a background worker, which calls a local Ollama model and updates the database. Once generation completes, a Named Entity Recognition (NER) pass runs automatically — entities are stored per story and surfaced in the API, CLI, and Streamlit UI.

**OSINT Intelligence Lab** (Phase 0/1): Ingests open scientific literature from arXiv and CrossRef, normalises documents into a common schema, runs a keyword-based dual-use risk classifier, and exposes the results through a REST API and an analyst-friendly Streamlit dashboard. Designed as a modular, plugin-based threat-intelligence platform that can grow to full Phase 4 capabilities (see roadmap below).

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [OSINT Lab Overview](#osint-lab-overview)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [API Reference](#api-reference)
- [OSINT API Reference](#osint-api-reference)
- [CLI Reference](#cli-reference)
- [Developer Guide](#developer-guide)
- [Upgrading to Redis (Enterprise Mode)](#upgrading-to-redis-enterprise-mode)
- [Troubleshooting](#troubleshooting)

---

## Architecture Overview

The project follows **hexagonal (ports and adapters) architecture**, also known as clean architecture. The core rule is that dependencies only point inward — the domain knows nothing about the database, HTTP, or Celery.

```
┌─────────────────────────────────────────────────────────────┐
│                      Interface Layer                        │
│         FastAPI routes · Pydantic schemas · CLI             │
│              (interface/ · main.py)                         │
└────────────────────────┬────────────────────────────────────┘
                         │ calls
┌────────────────────────▼────────────────────────────────────┐
│                    Application Layer                        │
│              Use cases · Orchestration                      │
│                   (application/)                            │
└──────────┬─────────────────────────────┬────────────────────┘
           │ calls                       │ calls
┌──────────▼──────────┐       ┌──────────▼──────────────────────────┐
│    Domain Layer     │       │         Infrastructure Layer         │
│ Entities · Ports    │◄──────│ SQLAlchemy · Ollama · spaCy · Celery │
│   (domain/)         │       │   (infrastructure/ · workers/)       │
└─────────────────────┘       └──────────────────────────────────────┘
```

### Dependency Rules

| Layer | May import from |
|---|---|
| Domain | Nothing (no framework imports) |
| Application | Domain only |
| Infrastructure | Application + Domain |
| Interface | Application only |
| Workers (Celery) | Application + Infrastructure |

### Story Lifecycle

Every story goes through a defined status pipeline, followed by an automatic NER pass:

```
POST /stories
     │
     ▼
[pending]  ──► Celery task enqueued
     │
     ▼
[generating]  ──► Ollama model called
     │
     ├── success ──► [completed] ──► NER pass ──► entities saved to DB
     └── failure ──► [failed]
```

1. **FastAPI** receives the request, validates the prompt, saves a `pending` story record, and immediately enqueues a Celery task — returning the story ID to the client.
2. **Celery worker** picks up the task, loads the story from the database, calls the Ollama adapter, and updates the record with the generated content.
3. **NER** runs in the same worker session after generation completes. `SpacyNERAdapter` extracts entities and writes them to the `story_entities` table. A NER failure is logged but does not fail the story.
4. **Streamlit frontend** polls `GET /stories/{id}` every 2 seconds until the status is `completed` or `failed`, then renders the story and its named entities.

---

## OSINT Lab Overview

The OSINT Intelligence Lab is layered on top of the existing hexagonal architecture using the same dependency rules. All OSINT-specific files are clearly namespaced (`osint_*`) so they never collide with the Story Generator.

### OSINT Pipeline

```
Open Data Sources (arXiv, CrossRef, …)
          │  collect()
          ▼
[Ingestion] ──► Deduplication ──► RawDocument persisted
          │
          ▼
[Dual-Use Classifier] ──► ThreatSignal persisted + document risk label updated
          │
          ▼
[REST API / Streamlit Dashboard] ──► Analyst review
```

1. **Ingest** (`POST /osint/ingest`): Calls the collector plugin(s) for the given query, deduplicates by `(source, external_id)`, and stores new documents.
2. **Classify** (`POST /osint/classify`): Runs the keyword-based dual-use classifier on all unclassified documents, storing `ThreatSignal` records and updating each document's `dual_use_risk` level.
3. **Browse** (`GET /osint/documents/`, `GET /osint/threat-signals/`): Paginated, filtered views of the intelligence store.
4. **Background ingestion** (Celery): `ingest_documents_task` ingests *and* classifies in one worker session.

### Ethics and Dual-Use Guardrails

- Every `ThreatSignal` records the exact keywords (`indicators`) that triggered it so analysts can verify or dismiss it quickly.
- `requires_review=True` is set on `high` and `critical` signals — the system does **not** take any automated action; a human analyst is always in the loop.
- The classifier is named `KeywordDualUseClassifier` and its limitations (false positives, vocabulary gaps) are documented in the source file.

### Adding a New Data Source

Create a class in `infrastructure/collectors/` that implements `DocumentCollectorPort`:

```python
# infrastructure/collectors/pubmed_collector.py
from domain.osint_interfaces import DocumentCollectorPort
from domain.osint_entities import RawDocument

class PubMedCollector(DocumentCollectorPort):
    source_name = "pubmed"

    def collect(self, query: str, max_results: int = 20) -> list[RawDocument]:
        # Call the PubMed E-utilities API …
        ...
```

Then register it in `infrastructure/collectors/__init__.py`:

```python
from infrastructure.collectors.pubmed_collector import PubMedCollector
CollectorRegistry.register(PubMedCollector())
```

No other code needs to change.

### Roadmap

| Phase | Status | Key capabilities |
|---|---|---|
| 0 — Research & seed | ✅ | arXiv + CrossRef collectors, dual-use keyword classifier |
| 1 — Core MVP | ✅ | REST API, Streamlit dashboard, Celery ingestion task |
| 2 — Priority Tracker | 🔜 | Grant sources (NIH, NSF), term extraction, trend charts |
| 3 — Influence & Forecasting | 🔜 | Citation graphs, co-authorship networks, time-series models |
| 4 — Strategic Framework | 🔜 | Rule engine, scenario views, LLM-assisted analyst summaries |

---

## Tech Stack

| Concern | Technology |
|---|---|
| API server | FastAPI + Uvicorn |
| Background tasks | Celery |
| Broker (local) | SQLite via `sqla+sqlite://` |
| Broker (enterprise) | Redis |
| Database | SQLite (async via `aiosqlite`) |
| ORM | SQLAlchemy 2.0 (async engine) |
| Config | Pydantic Settings |
| LLM | Ollama (local models) |
| NER | spaCy CPU (`en_core_web_sm`) |
| Frontend | Streamlit |
| HTTP client | HTTPX |
| OSINT collectors | arXiv Atom API, CrossRef REST API |
| Dual-use classifier | Keyword dictionary (Phase 1), extensible to ML (Phase 3) |

---

## Project Structure

```
fun-with-sql/
│
├── domain/                         # Core business rules — no framework imports
│   ├── entities.py                 # Story + NamedEntity dataclasses
│   ├── interfaces.py               # Ports: StoryRepositoryPort, StoryGeneratorPort, NERPort
│   ├── osint_entities.py           # RawDocument + ThreatSignal dataclasses
│   └── osint_interfaces.py         # Ports: DocumentRepositoryPort, DocumentCollectorPort, DualUseClassifierPort
│
├── application/                    # Use cases — orchestrate domain + ports
│   ├── use_cases.py                # Story use cases
│   └── osint_use_cases.py          # Ingest, Classify, List, Stats use cases
│
├── infrastructure/                 # Concrete adapters — implements domain ports
│   ├── database.py                 # Async SQLAlchemy engine + sessionmaker + init_db()
│   ├── models.py                   # StoryORM + StoryEntityORM
│   ├── repository.py               # AsyncSQLiteStoryRepository
│   ├── ollama_adapter.py           # OllamaStoryGenerator
│   ├── spacy_adapter.py            # SpacyNERAdapter
│   ├── osint_models.py             # DocumentORM + ThreatSignalORM
│   ├── osint_repository.py         # AsyncDocumentRepository
│   ├── dual_use_classifier.py      # KeywordDualUseClassifier
│   └── collectors/
│       ├── __init__.py             # Auto-registers all built-in collectors
│       ├── base.py                 # CollectorRegistry
│       ├── arxiv_collector.py      # arXiv Atom API connector
│       └── crossref_collector.py  # CrossRef REST API connector
│
├── interface/                      # FastAPI presentation layer
│   ├── api.py                      # FastAPI app + lifespan
│   ├── schemas.py                  # Story Pydantic models
│   ├── osint_schemas.py            # OSINT Pydantic models
│   ├── dependencies.py             # FastAPI dependency injection
│   └── routes/
│       ├── stories.py              # POST /stories, GET /stories, GET /stories/{id}
│       └── osint.py                # POST /osint/ingest, GET /osint/documents/, …
│
├── workers/                        # Celery task layer
│   ├── celery_app.py               # Celery configuration
│   └── tasks.py                    # generate_story_task + ingest_documents_task
│
├── frontend/
│   └── app.py                      # Streamlit UI (Story Generator + OSINT Dashboard)
│
├── main.py                         # CLI entry point
├── config.py                       # Pydantic Settings — reads from .env
├── requirements.txt
└── .env.example
```

---

## Prerequisites

- **Python 3.11+**
- **Ollama** installed and running locally — [ollama.com](https://ollama.com)
- At least one Ollama model pulled, e.g.:

  ```bash
  ollama pull cogito:latest
  ```

---

## Installation

```bash
# 1. Clone the repo
git clone <repo-url>
cd fun-with-sql

# 2. Create and activate a virtual environment
conda create -n stories python=3.12
conda activate stories

# 3. Install dependencies
pip install -r requirements.txt

# 4. Download the spaCy NER model (CPU, ~12 MB)
python -m spacy download en_core_web_sm
```

---

## Configuration

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

The defaults work out of the box for local development — no extra services needed.

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///stories.db` | Async SQLite database path |
| `CELERY_BROKER_URL` | `sqla+sqlite:///celery_broker.db` | Celery broker — SQLite locally, Redis for enterprise |
| `CELERY_RESULT_BACKEND` | `db+sqlite:///celery_results.db` | Celery result backend |
| `OSINT_WATCH_TOPICS` | `dual use research,gain of function,synthetic biology,autonomous weapons` | Comma-separated topics for scheduled ingestion |
| `OSINT_MAX_RESULTS_PER_SOURCE` | `20` | Max docs fetched per source per scheduled run |
| `DEFAULT_MODEL` | `cogito:latest` | Default Ollama model |
| `API_HOST` | `127.0.0.1` | FastAPI bind host |
| `API_PORT` | `8000` | FastAPI bind port |

---

## Running the Application

Start each component in a separate terminal. Order matters: API first, then worker, then frontend.

**Terminal 1 — FastAPI**
```bash
uvicorn interface.api:app --reload
```

**Terminal 2 — Celery worker**
```bash
celery -A workers.celery_app worker --loglevel=info
```
> On Windows, the `solo` pool is selected automatically (configured in `workers/celery_app.py`). On Linux/Mac, the default `prefork` pool is used.

**Terminal 3 — Streamlit frontend**
```bash
streamlit run frontend/app.py
```

The Streamlit UI will open at [http://localhost:8501](http://localhost:8501).  
The API is available at [http://localhost:8000](http://localhost:8000).  
Interactive API docs are at [http://localhost:8000/docs](http://localhost:8000/docs).

---

## API Reference

### `POST /stories/`

Submit a new story prompt. Returns immediately with a `202 Accepted` response. Generation and NER happen asynchronously in the Celery worker.

**Request body:**
```json
{
  "prompt": "A lighthouse keeper who discovers the light attracts something other than ships.",
  "model": "cogito:latest"
}
```

**Response `202`:**
```json
{
  "id": "3f2e1a...",
  "prompt": "A lighthouse keeper...",
  "content": "",
  "model": "cogito:latest",
  "status": "pending",
  "task_id": "fdc3d728-...",
  "created_at": "2026-04-09T20:07:00",
  "entities": []
}
```

Poll `GET /stories/{id}` until `status` is `completed`.

---

### `GET /stories/`

Returns a list of all stories (abbreviated, no content or entities).

**Response `200`:**
```json
[
  {
    "id": "3f2e1a...",
    "prompt": "A lighthouse keeper...",
    "model": "cogito:latest",
    "status": "completed",
    "created_at": "2026-04-09T20:07:00"
  }
]
```

---

### `GET /stories/{story_id}`

Returns the full story record including generated content and named entities.

**Response `200`:**
```json
{
  "id": "3f2e1a...",
  "prompt": "A lighthouse keeper...",
  "content": "The fog rolled in at dusk...",
  "model": "cogito:latest",
  "status": "completed",
  "task_id": "fdc3d728-...",
  "created_at": "2026-04-09T20:07:00",
  "entities": [
    { "text": "Maine", "label": "GPE", "start_char": 42, "end_char": 47 },
    { "text": "three nights", "label": "DATE", "start_char": 91, "end_char": 103 }
  ]
}
```

**Response `404`:** Story not found.

---

## OSINT API Reference

All OSINT endpoints are under the `/osint` prefix. Interactive docs: [http://localhost:8000/docs#/osint](http://localhost:8000/docs#/osint).

### `POST /osint/ingest`

Fetch documents matching a query from one or more sources, deduplicate, and persist.

**Request body:**
```json
{
  "query": "gain of function virology",
  "sources": ["arxiv", "crossref"],
  "max_per_source": 20
}
```

**Response `202`:**
```json
{
  "ingested": 12,
  "skipped": 3,
  "errors": [],
  "document_ids": ["uuid1", "uuid2", "…"]
}
```

---

### `POST /osint/classify`

Run the dual-use keyword classifier on all unclassified documents. Produces `ThreatSignal` records and updates each document's `dual_use_risk` label.

**Response `202`:**
```json
{ "classified": 12, "total_signals_generated": 4 }
```

---

### `GET /osint/documents/`

Paginated list of ingested documents. Supports query params: `source`, `domain`, `severity`, `limit`, `offset`.

---

### `GET /osint/documents/{document_id}`

Full document record including abstract, keywords, metadata, and associated threat signals.

---

### `GET /osint/threat-signals/`

Paginated list of threat signals. Supports query params: `severity` (`low|medium|high|critical`), `signal_type` (`biological|chemical|nuclear|cyber|autonomous_weapons`), `limit`, `offset`.

---

### `GET /osint/stats`

Dashboard aggregates: total documents, total signals, severity breakdown, and the five most recent high/critical signals.

---

### `GET /osint/sources`

Returns the names of all registered data source collectors.

```json
{ "sources": ["arxiv", "crossref"] }
```

---

## CLI Reference

The CLI works alongside the web stack. The `generate` command runs NER automatically after saving the story and prints a summary grouped by entity type. The `view` command displays entities for any previously generated story.

```bash
# Generate a story (blocks until Ollama responds — no Celery), then runs NER
python main.py generate --prompt "A robot who learns to paint" --model cogito:latest

# List all saved stories
python main.py list

# View a specific story by UUID (shows content + named entities)
python main.py view <story-id>
```

Example output from `generate`:

```
============================================================
The robot's first brushstroke was an accident...
============================================================

Saved. Story ID: 3f2e1a...

Running NER analysis...

Named Entities (8):
  DATE: three years, last Tuesday
  GPE: Tokyo
  PERSON: Dr. Reyes
  WORK_OF_ART: The Blue Canvas
```

---

## Developer Guide

### Adding a New LLM Provider

The LLM adapter is fully swappable. Create a new class in `infrastructure/` that implements `StoryGeneratorPort` from `domain/interfaces.py`:

```python
# infrastructure/openai_adapter.py
from openai import OpenAI
from domain.interfaces import StoryGeneratorPort

class OpenAIStoryGenerator(StoryGeneratorPort):
    def __init__(self, api_key: str, model: str = "gpt-4o") -> None:
        self._client = OpenAI(api_key=api_key)
        self._model = model

    def generate(self, prompt: str, model: str) -> str:
        response = self._client.chat.completions.create(
            model=model or self._model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content
```

Then inject it in `workers/tasks.py` instead of `OllamaStoryGenerator` — the use case and repository are untouched.

---

### Swapping the NER Model

`SpacyNERAdapter` accepts any spaCy pipeline name. To use a larger, more accurate model:

```bash
python -m spacy download en_core_web_trf   # transformer-based, GPU-optional
```

Then change the constructor argument in `workers/tasks.py` and `main.py`:

```python
_ner_adapter = SpacyNERAdapter(model="en_core_web_trf")
```

To replace spaCy entirely, implement `NERPort` from `domain/interfaces.py` in a new adapter class and inject it in the same two places.

---

### Adding a New API Endpoint

1. Add the route handler to `interface/routes/stories.py`.
2. If it needs a new schema shape, add it to `interface/schemas.py`.
3. If it requires new business logic, add a use case in `application/use_cases.py`.
4. Never add DB queries or LLM calls directly in the route.

Example — adding a `DELETE /stories/{id}` endpoint:

**Step 1** — add `delete` to the repository port (`domain/interfaces.py`):
```python
@abstractmethod
async def delete(self, story_id: UUID) -> None: ...
```

**Step 2** — implement it in `infrastructure/repository.py`:
```python
async def delete(self, story_id: UUID) -> None:
    result = await self._session.execute(
        select(StoryORM).where(StoryORM.id == str(story_id))
    )
    orm = result.scalar_one_or_none()
    if orm:
        await self._session.delete(orm)
        await self._session.commit()
```

**Step 3** — add the route to `interface/routes/stories.py`:
```python
@router.delete("/{story_id}", status_code=204)
async def delete_story(
    story_id: UUID,
    repo: AsyncSQLiteStoryRepository = Depends(get_story_repo),
) -> None:
    story = await repo.get_by_id(story_id)
    if story is None:
        raise HTTPException(status_code=404, detail="Story not found.")
    await repo.delete(story_id)
```

---

### Adding a New Use Case

Use cases live in `application/use_cases.py`. They accept ports (interfaces) via constructor injection and call them — never importing infrastructure directly.

```python
class RetryFailedStoryUseCase:
    def __init__(self, repository: StoryRepositoryPort) -> None:
        self._repository = repository

    async def execute(self, story_id: UUID) -> Story:
        story = await self._repository.get_by_id(story_id)
        if story is None:
            raise ValueError(f"Story {story_id} not found.")
        if story.status != "failed":
            raise ValueError("Only failed stories can be retried.")
        story.status = "pending"
        story.content = ""
        return await self._repository.update(story)
```

Then call it from a route and re-enqueue the Celery task.

---

### Adding a New Celery Task

1. Define the task function in `workers/tasks.py` using `@celery_app.task`.
2. Put async DB logic in a private `async def _async_*` coroutine and call it with `asyncio.run()`.
3. Follow the same pattern as `generate_story_task`: load data from DB (via repository), do work, update DB.

```python
@celery_app.task(
    bind=True,
    base=_BaseTask,
    name="workers.tasks.summarize_story",
    max_retries=3,
    default_retry_delay=10,
)
def summarize_story_task(self: Task, story_id: str) -> dict:
    try:
        asyncio.run(_async_summarize(story_id))
    except Exception as exc:
        raise self.retry(exc=exc)
    return {"story_id": story_id}
```

---

### Migrating the Database Schema

`init_db()` calls `create_all`, which creates missing tables but does **not** alter existing ones. New tables (like `story_entities`) are created automatically on next startup. When you add new **columns** to an existing table, run a one-time migration manually:

```bash
python -c "
import sqlite3
con = sqlite3.connect('stories.db')
con.execute('ALTER TABLE stories ADD COLUMN my_new_col TEXT')
con.commit()
"
```

For production or team environments, integrate [Alembic](https://alembic.sqlalchemy.org) to manage migrations properly.

---

### Running with a Different SQLite File

Set `DATABASE_URL` in your `.env`:

```env
DATABASE_URL=sqlite+aiosqlite:////absolute/path/to/my_stories.db
```

Note the four slashes for an absolute path on Unix; three for relative.

---

## Upgrading to Redis (Enterprise Mode)

Switch from the local SQLite broker to Redis by changing two lines in `.env` — zero code changes required:

```env
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1
```

Install the Redis Python client:

```bash
pip install redis>=5.0.0
```

Start Redis (Docker example):

```bash
docker run -d -p 6379:6379 redis:7-alpine
```

Restart the Celery worker and FastAPI server. The Streamlit frontend is unaffected.

For a managed Redis instance (e.g. AWS ElastiCache, Redis Cloud), simply update the URL:

```env
CELERY_BROKER_URL=redis://:password@your-host:6379/0
```

---

## Troubleshooting

### `spaCy model 'en_core_web_sm' not found`

The NER model has not been downloaded. Run:

```bash
python -m spacy download en_core_web_sm
```

Then restart the Celery worker (the model is loaded once at worker startup).

---

### `no such table: story_entities`

The `story_entities` table was added after your `stories.db` was created, but `init_db()` should create it automatically on next startup. If it doesn't, check that `StoryEntityORM` is imported in `infrastructure/models.py` and that `init_db()` is being called.

---

### `no such column: stories.status`

Your `stories.db` was created before the `status` and `task_id` columns were added. Run the one-time migration:

```bash
python -c "
import sqlite3
con = sqlite3.connect('stories.db')
con.execute(\"ALTER TABLE stories ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'completed'\")
con.execute('ALTER TABLE stories ADD COLUMN task_id VARCHAR(255)')
con.commit()
print('Migration complete.')
"
```

---

### Celery worker crashes on Windows (`ValueError: not enough values to unpack`)

The `prefork` pool is not compatible with Windows. The `workers/celery_app.py` file automatically selects `solo` pool on `win32`. If you see this error, verify you are importing from `workers.celery_app` (not a stale `.pyc`) and restart the worker.

---

### Ollama is not responding

Make sure the Ollama daemon is running and the model is pulled:

```bash
ollama serve          # start the daemon if not running
ollama pull cogito:latest
ollama list           # confirm the model is available
```

---

### Stories stay in `pending` forever

The Celery worker is not running, or the task failed silently. Check:

1. Worker terminal output for errors.
2. `GET /stories/{id}` — if status is `failed`, the worker ran but Ollama errored.
3. Confirm the broker DB file (`celery_broker.db`) exists and is not locked by another process.
