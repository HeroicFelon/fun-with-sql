from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass
class Story:
    prompt: str
    model: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=datetime.utcnow)
    content: str = ""           # empty until generation completes
    status: str = "pending"     # pending | generating | completed | failed
    task_id: str | None = None  # Celery task ID, set after enqueueing
