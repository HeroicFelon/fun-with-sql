from uuid import UUID

from domain.entities import Story
from domain.interfaces import NERPort, StoryGeneratorPort, StoryRepositoryPort


class CreatePendingStoryUseCase:
    """Creates a story record with status='pending'. Used by FastAPI before enqueueing Celery."""

    def __init__(self, repository: StoryRepositoryPort) -> None:
        self._repository = repository

    async def execute(self, prompt: str, model: str) -> Story:
        if not prompt.strip():
            raise ValueError("Prompt cannot be empty.")
        story = Story(prompt=prompt.strip(), model=model, status="pending")
        return await self._repository.save(story)


class GenerateStoryUseCase:
    """Loads a pending story, generates content, and updates the DB. Used by Celery tasks."""

    def __init__(
        self,
        generator: StoryGeneratorPort,
        repository: StoryRepositoryPort,
    ) -> None:
        self._generator = generator
        self._repository = repository

    async def execute(self, story_id: UUID) -> Story:
        story = await self._repository.get_by_id(story_id)
        if story is None:
            raise ValueError(f"Story {story_id} not found.")

        story.status = "generating"
        await self._repository.update(story)

        try:
            story.content = self._generator.generate(story.prompt, story.model)
            story.status = "completed"
        except Exception:
            story.status = "failed"
            await self._repository.update(story)
            raise

        return await self._repository.update(story)


class GenerateAndSaveStoryUseCase:
    """Single-shot generation for the CLI — generate + save in one step."""

    def __init__(
        self,
        generator: StoryGeneratorPort,
        repository: StoryRepositoryPort,
    ) -> None:
        self._generator = generator
        self._repository = repository

    async def execute(self, prompt: str, model: str = "cogito:latest") -> Story:
        if not prompt.strip():
            raise ValueError("Prompt cannot be empty.")
        content = self._generator.generate(prompt, model)
        story = Story(prompt=prompt, content=content, model=model, status="completed")
        return await self._repository.save(story)


class RunNERUseCase:
    """Extracts named entities from a completed story and persists them."""

    def __init__(self, ner: NERPort, repository: StoryRepositoryPort) -> None:
        self._ner = ner
        self._repository = repository

    async def execute(self, story_id: UUID) -> Story:
        story = await self._repository.get_by_id(story_id)
        if story is None:
            raise ValueError(f"Story {story_id} not found.")
        if not story.content:
            raise ValueError(f"Story {story_id} has no content to analyze.")
        entities = self._ner.extract(story.content)
        await self._repository.save_entities(story_id, entities)
        story.entities = entities
        return story
