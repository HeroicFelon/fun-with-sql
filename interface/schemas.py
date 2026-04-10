from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, field_validator


class StoryCreateRequest(BaseModel):
    prompt: str
    model: str = "cogito:latest"

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Prompt cannot be empty.")
        return v.strip()


class NamedEntityResponse(BaseModel):
    text: str
    label: str
    start_char: int
    end_char: int


class StoryResponse(BaseModel):
    id: UUID
    prompt: str
    content: str
    model: str
    status: str
    task_id: str | None
    created_at: datetime
    entities: list[NamedEntityResponse] = []

    model_config = {"from_attributes": True}


class StoryListItem(BaseModel):
    id: UUID
    prompt: str
    model: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
