from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database — aiosqlite driver for async SQLite
    DATABASE_URL: str = "sqlite+aiosqlite:///stories.db"

    # Celery broker & result backend.
    #
    # Local mode (default) — SQLite, no extra service required:
    #   CELERY_BROKER_URL=sqla+sqlite:///celery_broker.db
    #   CELERY_RESULT_BACKEND=db+sqlite:///celery_results.db
    #
    # Enterprise mode — swap to Redis with zero code changes:
    #   CELERY_BROKER_URL=redis://localhost:6379/0
    #   CELERY_RESULT_BACKEND=redis://localhost:6379/1
    CELERY_BROKER_URL: str = "sqla+sqlite:///celery_broker.db"
    CELERY_RESULT_BACKEND: str = "db+sqlite:///celery_results.db"

    # Ollama default model
    DEFAULT_MODEL: str = "cogito:latest"

    # FastAPI server
    API_HOST: str = "127.0.0.1"
    API_PORT: int = 8000

    # OSINT Intelligence Lab
    # Comma-separated list of default topics to watch (used for scheduled ingestion)
    OSINT_WATCH_TOPICS: str = "dual use research,gain of function,synthetic biology,autonomous weapons"
    # Default max results per source per scheduled ingestion run
    OSINT_MAX_RESULTS_PER_SOURCE: int = 20

    model_config = {"env_file": ".env", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
