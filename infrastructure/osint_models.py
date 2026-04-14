"""
OSINT Intelligence Lab — SQLAlchemy ORM Models

These are the persistence layer representations of :class:`RawDocument` and
:class:`ThreatSignal`.  They live in the same ``Base`` metadata as the
existing Story models so ``init_db()`` creates all tables in one call.
"""
import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.database import Base


class DocumentORM(Base):
    __tablename__ = "osint_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    abstract: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    authors_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    published_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    domain: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    dual_use_risk: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)

    # ------------------------------------------------------------------
    # Helpers — keep JSON serialisation out of the repository layer
    # ------------------------------------------------------------------

    @property
    def authors(self) -> list[str]:
        return json.loads(self.authors_json)

    @authors.setter
    def authors(self, value: list[str]) -> None:
        self.authors_json = json.dumps(value)

    @property
    def keywords(self) -> list[str]:
        return json.loads(self.keywords_json)

    @keywords.setter
    def keywords(self, value: list[str]) -> None:
        self.keywords_json = json.dumps(value)

    @property
    def extra_metadata(self) -> dict:
        return json.loads(self.metadata_json)

    @extra_metadata.setter
    def extra_metadata(self, value: dict) -> None:
        self.metadata_json = json.dumps(value)


class ThreatSignalORM(Base):
    __tablename__ = "osint_threat_signals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("osint_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    signal_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    indicators_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    dual_use_warning: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    requires_review: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    @property
    def indicators(self) -> list[str]:
        return json.loads(self.indicators_json)

    @indicators.setter
    def indicators(self, value: list[str]) -> None:
        self.indicators_json = json.dumps(value)
