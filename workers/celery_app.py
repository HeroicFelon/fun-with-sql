import sys

from celery import Celery

from config import get_settings

settings = get_settings()

celery_app = Celery(
    "story_generator",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,            # ack only after task completes (safe retries)
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,   # one task at a time per worker (LLM calls are long)
    task_time_limit=600,            # hard kill after 10 min
    task_soft_time_limit=540,       # SIGTERM at 9 min so task can clean up
    # Windows doesn't support fork — solo pool runs tasks in the main process.
    # On Linux/Mac the default prefork pool is used instead.
    **{"worker_pool": "solo"} if sys.platform == "win32" else {},
)
