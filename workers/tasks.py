import asyncio
import logging
from uuid import UUID

from celery import Task

from application.osint_use_cases import ClassifyDocumentUseCase, IngestDocumentsUseCase
from application.use_cases import GenerateStoryUseCase, RunNERUseCase
from infrastructure.collectors import CollectorRegistry
from infrastructure.database import AsyncSessionLocal
from infrastructure.dual_use_classifier import KeywordDualUseClassifier
from infrastructure.ollama_adapter import OllamaStoryGenerator
from infrastructure.osint_repository import AsyncDocumentRepository
from infrastructure.repository import AsyncSQLiteStoryRepository
from infrastructure.spacy_adapter import SpacyNERAdapter
from workers.celery_app import celery_app

logger = logging.getLogger(__name__)

_ner_adapter = SpacyNERAdapter()
_classifier = KeywordDualUseClassifier()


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


# ---------------------------------------------------------------------------
# OSINT Ingestion Task
# ---------------------------------------------------------------------------

@celery_app.task(
    bind=True,
    base=_BaseTask,
    name="workers.tasks.ingest_documents",
    max_retries=2,
    default_retry_delay=30,
)
def ingest_documents_task(
    self: Task,
    query: str,
    sources: list[str] | None = None,
    max_per_source: int = 20,
) -> dict:
    """
    Collect documents for *query* from the specified sources, deduplicate,
    persist new documents, and run the dual-use classifier on each one.

    Returns an ingestion + classification summary dict.
    """
    try:
        return asyncio.run(_async_ingest(query, sources or ["arxiv", "crossref"], max_per_source))
    except Exception as exc:
        logger.error("Ingestion task failed for query '%s': %s", query, exc)
        raise self.retry(exc=exc)


async def _async_ingest(
    query: str,
    sources: list[str],
    max_per_source: int,
) -> dict:
    collectors = [CollectorRegistry.get(name) for name in sources]
    async with AsyncSessionLocal() as session:
        repo = AsyncDocumentRepository(session)

        # Ingest
        ingest_uc = IngestDocumentsUseCase(collectors, repo)
        ingest_result = await ingest_uc.execute(query, max_per_source=max_per_source)

        # Classify each new document
        classify_uc = ClassifyDocumentUseCase(_classifier, repo)
        signal_count = 0
        for doc_id_str in ingest_result.get("document_ids", []):
            try:
                _, signals = await classify_uc.execute(UUID(doc_id_str))
                signal_count += len(signals)
            except Exception:
                logger.exception("Classification failed for document %s", doc_id_str)

    return {**ingest_result, "signals_generated": signal_count}
