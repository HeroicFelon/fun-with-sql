import asyncio
import logging
from uuid import UUID

from celery import Task

from application.use_cases import GenerateStoryUseCase, RunNERUseCase
from infrastructure.database import AsyncSessionLocal
from infrastructure.ollama_adapter import OllamaStoryGenerator
from infrastructure.repository import AsyncSQLiteStoryRepository
from infrastructure.spacy_adapter import SpacyNERAdapter
from workers.celery_app import celery_app

logger = logging.getLogger(__name__)

_ner_adapter = SpacyNERAdapter()


class _BaseTask(Task):
    abstract = True

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        logger.error("Task %s failed: %s", task_id, exc, exc_info=einfo)

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        logger.warning("Task %s retrying: %s", task_id, exc)


@celery_app.task(
    bind=True,
    base=_BaseTask,
    name="workers.tasks.generate_story",
    max_retries=3,
    default_retry_delay=10,
)
def generate_story_task(self: Task, story_id: str) -> dict:
    """Generate story content for the given story_id and update the DB."""
    try:
        asyncio.run(_async_generate(story_id))
    except Exception as exc:
        logger.error("Story %s generation failed: %s", story_id, exc)
        raise self.retry(exc=exc)
    return {"story_id": story_id, "status": "completed"}


async def _async_generate(story_id: str) -> None:
    async with AsyncSessionLocal() as session:
        repo = AsyncSQLiteStoryRepository(session)
        generator = OllamaStoryGenerator()
        use_case = GenerateStoryUseCase(generator, repo)
        story = await use_case.execute(UUID(story_id))

        if story.status == "completed":
            try:
                ner_use_case = RunNERUseCase(_ner_adapter, repo)
                await ner_use_case.execute(UUID(story_id))
            except Exception:
                logger.exception("NER failed for story %s — continuing without entities.", story_id)
