"""
OSINT Intelligence Lab — Application Use Cases

These use cases orchestrate domain entities and ports (interfaces) without
knowing about databases, HTTP, Celery, or any other framework.
"""
from __future__ import annotations

import logging
from uuid import UUID

from domain.osint_entities import RawDocument, ThreatSignal
from domain.osint_interfaces import (
    DocumentCollectorPort,
    DocumentRepositoryPort,
    DualUseClassifierPort,
)

logger = logging.getLogger(__name__)


class IngestDocumentsUseCase:
    """
    Collect documents from one or more sources, deduplicate against the
    existing store, persist new documents, and return an ingestion summary.
    """

    def __init__(
        self,
        collectors: list[DocumentCollectorPort],
        repository: DocumentRepositoryPort,
    ) -> None:
        self._collectors = collectors
        self._repository = repository

    async def execute(self, query: str, max_per_source: int = 20) -> dict:
        new_docs: list[RawDocument] = []
        skipped = 0
        errors: list[str] = []

        for collector in self._collectors:
            try:
                raw = collector.collect(query, max_results=max_per_source)
            except Exception as exc:
                msg = f"Collector '{collector.source_name}' failed: {exc}"
                logger.error(msg)
                errors.append(msg)
                continue

            for doc in raw:
                existing = await self._repository.get_document_by_external_id(
                    doc.source, doc.external_id
                )
                if existing is not None:
                    skipped += 1
                    continue
                await self._repository.save_document(doc)
                new_docs.append(doc)

        logger.info(
            "Ingestion complete: %d new, %d skipped, %d errors",
            len(new_docs), skipped, len(errors),
        )
        return {
            "ingested": len(new_docs),
            "skipped": skipped,
            "errors": errors,
            "document_ids": [str(d.id) for d in new_docs],
        }


class ClassifyDocumentUseCase:
    """
    Run the dual-use classifier against a single document, persist any
    signals, and update the document's ``dual_use_risk`` level.
    """

    def __init__(
        self,
        classifier: DualUseClassifierPort,
        repository: DocumentRepositoryPort,
    ) -> None:
        self._classifier = classifier
        self._repository = repository

    async def execute(self, document_id: UUID) -> tuple[RawDocument, list[ThreatSignal]]:
        doc = await self._repository.get_document_by_id(document_id)
        if doc is None:
            raise ValueError(f"Document {document_id} not found.")

        signals = self._classifier.classify(doc)

        saved_signals: list[ThreatSignal] = []
        for signal in signals:
            saved = await self._repository.save_signal(signal)
            saved_signals.append(saved)

        # Elevate document risk label to the worst signal severity
        _SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "none": 0}
        if saved_signals:
            worst = max(saved_signals, key=lambda s: _SEVERITY_ORDER.get(s.severity, 0))
            doc.dual_use_risk = worst.severity
        else:
            doc.dual_use_risk = "none"

        await self._repository.update_document(doc)
        return doc, saved_signals


class ClassifyAllPendingUseCase:
    """Run :class:`ClassifyDocumentUseCase` for every unclassified document."""

    def __init__(
        self,
        classifier: DualUseClassifierPort,
        repository: DocumentRepositoryPort,
    ) -> None:
        self._classify = ClassifyDocumentUseCase(classifier, repository)
        self._repository = repository

    async def execute(self) -> dict:
        # List all documents without a risk label
        unclassified = await self._repository.list_documents(limit=500)
        unclassified = [d for d in unclassified if d.dual_use_risk is None]

        total_signals = 0
        for doc in unclassified:
            try:
                _, signals = await self._classify.execute(doc.id)
                total_signals += len(signals)
            except Exception as exc:
                logger.error("Classification failed for %s: %s", doc.id, exc)

        return {
            "classified": len(unclassified),
            "total_signals_generated": total_signals,
        }


class ListDocumentsUseCase:
    """Return a filtered, paginated list of ingested documents."""

    def __init__(self, repository: DocumentRepositoryPort) -> None:
        self._repository = repository

    async def execute(
        self,
        *,
        source: str | None = None,
        domain: str | None = None,
        severity: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[RawDocument]:
        return await self._repository.list_documents(
            source=source,
            domain=domain,
            severity=severity,
            limit=limit,
            offset=offset,
        )


class GetDocumentUseCase:
    """Fetch a single document with its associated threat signals."""

    def __init__(self, repository: DocumentRepositoryPort) -> None:
        self._repository = repository

    async def execute(self, document_id: UUID) -> tuple[RawDocument, list[ThreatSignal]]:
        doc = await self._repository.get_document_by_id(document_id)
        if doc is None:
            raise ValueError(f"Document {document_id} not found.")
        signals = await self._repository.get_signals_for_document(document_id)
        return doc, signals


class ListThreatSignalsUseCase:
    """Return a filtered, paginated list of threat signals."""

    def __init__(self, repository: DocumentRepositoryPort) -> None:
        self._repository = repository

    async def execute(
        self,
        *,
        severity: str | None = None,
        signal_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ThreatSignal]:
        return await self._repository.list_signals(
            severity=severity,
            signal_type=signal_type,
            limit=limit,
            offset=offset,
        )


class GetDashboardStatsUseCase:
    """Aggregate metrics for the analyst dashboard."""

    def __init__(self, repository: DocumentRepositoryPort) -> None:
        self._repository = repository

    async def execute(self) -> dict:
        total_docs = await self._repository.count_documents()
        total_signals = await self._repository.count_signals()

        # Severity breakdown
        severity_counts: dict[str, int] = {}
        for sev in ("critical", "high", "medium", "low", "none"):
            docs = await self._repository.list_documents(severity=sev, limit=1000)
            severity_counts[sev] = len(docs)

        # Recent high-priority signals
        high_signals = await self._repository.list_signals(
            severity="high", limit=5
        )
        critical_signals = await self._repository.list_signals(
            severity="critical", limit=5
        )

        return {
            "total_documents": total_docs,
            "total_signals": total_signals,
            "severity_breakdown": severity_counts,
            "recent_high_signals": [
                {
                    "id": str(s.id),
                    "signal_type": s.signal_type,
                    "severity": s.severity,
                    "confidence": s.confidence,
                    "explanation": s.explanation[:120],
                }
                for s in critical_signals + high_signals
            ],
        }
