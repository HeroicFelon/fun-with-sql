"""
OSINT Intelligence Lab — Pydantic v2 API Schemas
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class IngestRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="Search query")
    sources: list[str] = Field(
        default=["arxiv", "crossref"],
        description="Source collectors to use",
    )
    max_per_source: int = Field(
        default=20, ge=1, le=100,
        description="Maximum results to fetch per source",
    )


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class ThreatSignalResponse(BaseModel):
    id: UUID
    document_id: UUID
    signal_type: str
    confidence: float
    severity: str
    indicators: list[str]
    explanation: str
    dual_use_warning: bool
    requires_review: bool
    created_at: datetime


class DocumentListItem(BaseModel):
    id: UUID
    title: str
    source: str
    external_id: str
    authors: list[str]
    published_date: datetime | None
    language: str
    domain: str | None
    dual_use_risk: str | None
    ingested_at: datetime
    url: str | None


class DocumentResponse(BaseModel):
    id: UUID
    title: str
    abstract: str
    source: str
    external_id: str
    authors: list[str]
    published_date: datetime | None
    url: str | None
    language: str
    domain: str | None
    keywords: list[str]
    metadata: dict
    ingested_at: datetime
    dual_use_risk: str | None
    signals: list[ThreatSignalResponse] = Field(default_factory=list)


class IngestResponse(BaseModel):
    ingested: int
    skipped: int
    errors: list[str]
    document_ids: list[str]


class DashboardStats(BaseModel):
    total_documents: int
    total_signals: int
    severity_breakdown: dict[str, int]
    recent_high_signals: list[dict]
