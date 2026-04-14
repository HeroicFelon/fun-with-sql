from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.database import AsyncSessionLocal
from infrastructure.osint_repository import AsyncDocumentRepository
from infrastructure.repository import AsyncSQLiteStoryRepository


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def get_story_repo(
    session: AsyncSession = Depends(get_db),
) -> AsyncSQLiteStoryRepository:
    return AsyncSQLiteStoryRepository(session)


async def get_document_repo(
    session: AsyncSession = Depends(get_db),
) -> AsyncDocumentRepository:
    return AsyncDocumentRepository(session)
