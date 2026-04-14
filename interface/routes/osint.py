"""
OSINT Intelligence Lab — FastAPI routes

Endpoints:
  POST /osint/ingest             Trigger document ingestion
  POST /osint/classify           Run dual-use classifier on all unclassified docs
  GET  /osint/documents/         List ingested documents (filterable, paginated)
  GET  /osint/documents/{id}     Full document + threat signals
  GET  /osint/threat-signals/    List threat signals (filterable, paginated)
  GET  /osint/stats              Dashboard aggregates
  GET  /osint/sources            Available collector source names
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from application.osint_use_cases import (
    ClassifyAllPendingUseCase,
    ClassifyDocumentUseCase,
    GetDashboardStatsUseCase,
    GetDocumentUseCase,
    IngestDocumentsUseCase,
    ListDocumentsUseCase,
    ListThreatSignalsUseCase,
)
from infrastructure.collectors import CollectorRegistry
from infrastructure.dual_use_classifier import KeywordDualUseClassifier
from infrastructure.osint_repository import AsyncDocumentRepository
from interface.dependencies import get_document_repo
from interface.osint_schemas import (
    DashboardStats,
    DocumentListItem,
    DocumentResponse,
    IngestRequest,
    IngestResponse,
    ThreatSignalResponse,
)

router = APIRouter()

_classifier = KeywordDualUseClassifier()


def _signal_response(s) -> ThreatSignalResponse:
    return ThreatSignalResponse(
        id=s.id,
        document_id=s.document_id,
        signal_type=s.signal_type,
        confidence=s.confidence,
        severity=s.severity,
        indicators=s.indicators,
        explanation=s.explanation,
        dual_use_warning=s.dual_use_warning,
        requires_review=s.requires_review,
        created_at=s.created_at,
    )


def _doc_list_item(doc) -> DocumentListItem:
    return DocumentListItem(
        id=doc.id,
        title=doc.title,
        source=doc.source,
        external_id=doc.external_id,
        authors=doc.authors,
        published_date=doc.published_date,
        language=doc.language,
        domain=doc.domain,
        dual_use_risk=doc.dual_use_risk,
        ingested_at=doc.ingested_at,
        url=doc.url,
    )


def _doc_response(doc, signals) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        title=doc.title,
        abstract=doc.abstract,
        source=doc.source,
        external_id=doc.external_id,
        authors=doc.authors,
        published_date=doc.published_date,
        url=doc.url,
        language=doc.language,
        domain=doc.domain,
        keywords=doc.keywords,
        metadata=doc.metadata,
        ingested_at=doc.ingested_at,
        dual_use_risk=doc.dual_use_risk,
        signals=[_signal_response(s) for s in signals],
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/ingest", response_model=IngestResponse, status_code=202)
async def ingest_documents(
    body: IngestRequest,
    repo: AsyncDocumentRepository = Depends(get_document_repo),
) -> IngestResponse:
    """
    Trigger document ingestion from the requested sources.

    Documents that already exist (matched by source + external_id) are
    skipped to avoid duplication.  The response includes the IDs of newly
    ingested documents so callers can immediately classify them.
    """
    collectors = []
    for source_name in body.sources:
        try:
            collectors.append(CollectorRegistry.get(source_name))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    use_case = IngestDocumentsUseCase(collectors, repo)
    result = await use_case.execute(body.query, max_per_source=body.max_per_source)
    return IngestResponse(**result)


@router.post("/classify", status_code=202)
async def classify_pending(
    repo: AsyncDocumentRepository = Depends(get_document_repo),
) -> dict:
    """
    Run the dual-use classifier on every document that has not yet been
    classified.  Returns a summary of classified documents and generated
    signals.

    **Ethical note**: this endpoint only generates analyst-review *signals*.
    It does not block, flag, or act on any document automatically.
    """
    use_case = ClassifyAllPendingUseCase(_classifier, repo)
    return await use_case.execute()


@router.get("/documents/", response_model=list[DocumentListItem])
async def list_documents(
    source: str | None = Query(None, description="Filter by source (arxiv, crossref, …)"),
    domain: str | None = Query(None, description="Filter by research domain"),
    severity: str | None = Query(None, description="Filter by dual-use risk severity"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    repo: AsyncDocumentRepository = Depends(get_document_repo),
) -> list[DocumentListItem]:
    use_case = ListDocumentsUseCase(repo)
    docs = await use_case.execute(
        source=source, domain=domain, severity=severity,
        limit=limit, offset=offset,
    )
    return [_doc_list_item(d) for d in docs]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: UUID,
    repo: AsyncDocumentRepository = Depends(get_document_repo),
) -> DocumentResponse:
    use_case = GetDocumentUseCase(repo)
    try:
        doc, signals = await use_case.execute(document_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _doc_response(doc, signals)


@router.get("/threat-signals/", response_model=list[ThreatSignalResponse])
async def list_threat_signals(
    severity: str | None = Query(None, description="low | medium | high | critical"),
    signal_type: str | None = Query(None, description="biological | chemical | nuclear | cyber | autonomous_weapons"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    repo: AsyncDocumentRepository = Depends(get_document_repo),
) -> list[ThreatSignalResponse]:
    use_case = ListThreatSignalsUseCase(repo)
    signals = await use_case.execute(
        severity=severity, signal_type=signal_type,
        limit=limit, offset=offset,
    )
    return [_signal_response(s) for s in signals]


@router.get("/stats", response_model=DashboardStats)
async def dashboard_stats(
    repo: AsyncDocumentRepository = Depends(get_document_repo),
) -> DashboardStats:
    use_case = GetDashboardStatsUseCase(repo)
    stats = await use_case.execute()
    return DashboardStats(**stats)


@router.get("/sources")
async def list_sources() -> dict:
    """Return the names of all registered collector sources."""
    return {"sources": CollectorRegistry.names()}
