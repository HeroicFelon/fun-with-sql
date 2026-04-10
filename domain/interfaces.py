from abc import ABC, abstractmethod
from uuid import UUID

from domain.entities import NamedEntity, Story


class StoryGeneratorPort(ABC):
    @abstractmethod
    def generate(self, prompt: str, model: str) -> str: ...


class NERPort(ABC):
    @abstractmethod
    def extract(self, text: str) -> list[NamedEntity]: ...


class StoryRepositoryPort(ABC):
    @abstractmethod
    async def save(self, story: Story) -> Story: ...

    @abstractmethod
    async def list_all(self) -> list[Story]: ...

    @abstractmethod
    async def get_by_id(self, story_id: UUID) -> Story | None: ...

    @abstractmethod
    async def update(self, story: Story) -> Story: ...

    @abstractmethod
    async def save_entities(self, story_id: UUID, entities: list[NamedEntity]) -> None: ...
