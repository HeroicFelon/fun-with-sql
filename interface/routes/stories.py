from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from application.use_cases import CreatePendingStoryUseCase
from infrastructure.repository import AsyncSQLiteStoryRepository
from interface.dependencies import get_story_repo
from interface.schemas import NamedEntityResponse, StoryCreateRequest, StoryListItem, StoryResponse
from workers.tasks import generate_story_task

router = APIRouter()


def _entity_responses(story) -> list[NamedEntityResponse]:
    return [
        NamedEntityResponse(
            text=e.text, label=e.label, start_char=e.start_char, end_char=e.end_char
        )
        for e in story.entities
    ]


@router.post("/", response_model=StoryResponse, status_code=202)
async def create_story(
    body: StoryCreateRequest,
    repo: AsyncSQLiteStoryRepository = Depends(get_story_repo),
) -> StoryResponse:
    use_case = CreatePendingStoryUseCase(repo)
    story = await use_case.execute(body.prompt, body.model)

    task = generate_story_task.delay(str(story.id))
    story.task_id = str(task.id)
    await repo.update(story)

    return StoryResponse(
        id=story.id,
        prompt=story.prompt,
        content=story.content,
        model=story.model,
        status=story.status,
        task_id=story.task_id,
        created_at=story.created_at,
        entities=_entity_responses(story),
    )


@router.get("/", response_model=list[StoryListItem])
async def list_stories(
    repo: AsyncSQLiteStoryRepository = Depends(get_story_repo),
) -> list[StoryListItem]:
    stories = await repo.list_all()
    return [
        StoryListItem(
            id=s.id,
            prompt=s.prompt,
            model=s.model,
            status=s.status,
            created_at=s.created_at,
        )
        for s in stories
    ]


@router.get("/{story_id}", response_model=StoryResponse)
async def get_story(
    story_id: UUID,
    repo: AsyncSQLiteStoryRepository = Depends(get_story_repo),
) -> StoryResponse:
    story = await repo.get_by_id(story_id)
    if story is None:
        raise HTTPException(status_code=404, detail="Story not found.")
    return StoryResponse(
        id=story.id,
        prompt=story.prompt,
        content=story.content,
        model=story.model,
        status=story.status,
        task_id=story.task_id,
        created_at=story.created_at,
        entities=_entity_responses(story),
    )
