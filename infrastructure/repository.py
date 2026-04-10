from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.entities import Story
from domain.interfaces import StoryRepositoryPort
from infrastructure.models import StoryORM


class AsyncSQLiteStoryRepository(StoryRepositoryPort):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, story: Story) -> Story:
        orm = StoryORM(
            id=str(story.id),
            prompt=story.prompt,
            content=story.content,
            model=story.model,
            status=story.status,
            task_id=story.task_id,
            created_at=story.created_at,
        )
        self._session.add(orm)
        await self._session.commit()
        return story

    async def list_all(self) -> list[Story]:
        result = await self._session.execute(
            select(StoryORM).order_by(StoryORM.created_at.desc())
        )
        return [self._to_domain(row) for row in result.scalars().all()]

    async def get_by_id(self, story_id: UUID) -> Story | None:
        result = await self._session.execute(
            select(StoryORM).where(StoryORM.id == str(story_id))
        )
        row = result.scalar_one_or_none()
        return self._to_domain(row) if row else None

    async def update(self, story: Story) -> Story:
        result = await self._session.execute(
            select(StoryORM).where(StoryORM.id == str(story.id))
        )
        orm = result.scalar_one()
        orm.content = story.content
        orm.status = story.status
        orm.task_id = story.task_id
        await self._session.commit()
        return story

    def _to_domain(self, orm: StoryORM) -> Story:
        return Story(
            id=UUID(orm.id),
            prompt=orm.prompt,
            content=orm.content,
            model=orm.model,
            status=orm.status,
            task_id=orm.task_id,
            created_at=orm.created_at,
        )
