"""
OSINT Intelligence Lab — Domain Entities

These dataclasses represent the core business objects for the OSINT and
research-intelligence pipeline. They are framework-agnostic: no SQLAlchemy,
no FastAPI, no Celery imports are allowed here.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4


@dataclass
class RawDocument:
    """
    A normalized document ingested from any open data source (arXiv,
    CrossRef, patent offices, CTI feeds, …).

    The ``external_id`` uniquely identifies the document within its source
    (e.g. an arXiv ID or a DOI) and is used for deduplication.
    """

    title: str
    abstract: str
    source: str                         # e.g. "arxiv", "crossref"
    external_id: str                    # arXiv ID, DOI, patent number, …
    authors: list[str] = field(default_factory=list)
    published_date: datetime | None = None
    url: str | None = None
    language: str = "en"                # ISO-639-1 code detected at ingest
    domain: str | None = None           # biology, cyber, chemistry, …
    keywords: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    id: UUID = field(default_factory=uuid4)
    ingested_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    # Dual-use risk label set by the threat engine — None until classified
    dual_use_risk: str | None = None    # none | low | medium | high | critical


@dataclass
class ThreatSignal:
    """
    A structured risk assessment produced by the Threat Intelligence Engine
    for a single :class:`RawDocument`.

    ``indicators`` are the matched keywords / NER spans that triggered the
    signal so analysts can verify them quickly.
    """

    document_id: UUID
    signal_type: str            # dual_use | biological | chemical | nuclear | cyber | autonomous_weapons
    confidence: float           # 0.0 – 1.0
    severity: str               # low | medium | high | critical
    indicators: list[str] = field(default_factory=list)
    explanation: str = ""
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    # Ethical / dual-use metadata following NLG ethics checklist guidance
    dual_use_warning: bool = False
    requires_review: bool = False
