"""
OSINT Intelligence Lab — Document & ThreatSignal Repository

Implements :class:`DocumentRepositoryPort` on top of the existing async
SQLite engine.  The same deduplication key (source + external_id) that
collectors use to avoid re-ingesting documents is enforced here.
"""
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.osint_entities import RawDocument, ThreatSignal
from domain.osint_interfaces import DocumentRepositoryPort
from infrastructure.osint_models import DocumentORM, ThreatSignalORM


class AsyncDocumentRepository(DocumentRepositoryPort):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------

    async def save_document(self, doc: RawDocument) -> RawDocument:
        orm = DocumentORM(
            id=str(doc.id),
            title=doc.title,
            abstract=doc.abstract,
            source=doc.source,
            external_id=doc.external_id,
            published_date=doc.published_date,
            url=doc.url,
            language=doc.language,
            domain=doc.domain,
            dual_use_risk=doc.dual_use_risk,
            ingested_at=doc.ingested_at,
        )
        orm.authors = doc.authors
        orm.keywords = doc.keywords
        orm.extra_metadata = doc.metadata
        self._session.add(orm)
        await self._session.commit()
        return doc

    async def get_document_by_id(self, doc_id: UUID) -> RawDocument | None:
        result = await self._session.execute(
            select(DocumentORM).where(DocumentORM.id == str(doc_id))
        )
        row = result.scalar_one_or_none()
        return self._to_domain(row) if row else None

    async def get_document_by_external_id(
        self, source: str, external_id: str
    ) -> RawDocument | None:
        result = await self._session.execute(
            select(DocumentORM).where(
                DocumentORM.source == source,
                DocumentORM.external_id == external_id,
            )
        )
        row = result.scalar_one_or_none()
        return self._to_domain(row) if row else None

    async def list_documents(
        self,
        *,
        source: str | None = None,
        domain: str | None = None,
        severity: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[RawDocument]:
        q = select(DocumentORM).order_by(DocumentORM.ingested_at.desc())
        if source:
            q = q.where(DocumentORM.source == source)
        if domain:
            q = q.where(DocumentORM.domain == domain)
        if severity:
            q = q.where(DocumentORM.dual_use_risk == severity)
        q = q.limit(limit).offset(offset)
        result = await self._session.execute(q)
        return [self._to_domain(row) for row in result.scalars().all()]

    async def update_document(self, doc: RawDocument) -> RawDocument:
        result = await self._session.execute(
            select(DocumentORM).where(DocumentORM.id == str(doc.id))
        )
        orm = result.scalar_one()
        orm.domain = doc.domain
        orm.language = doc.language
        orm.dual_use_risk = doc.dual_use_risk
        orm.keywords = doc.keywords
        orm.extra_metadata = doc.metadata
        await self._session.commit()
        return doc

    async def count_documents(self) -> int:
        result = await self._session.execute(select(func.count()).select_from(DocumentORM))
        return result.scalar_one()

    async def count_documents_by_severity(self) -> dict[str, int]:
        result = await self._session.execute(
            select(
                DocumentORM.dual_use_risk,
                func.count().label("cnt"),
            ).group_by(DocumentORM.dual_use_risk)
        )
        rows = result.all()
        counts: dict[str, int] = {
            "critical": 0, "high": 0, "medium": 0, "low": 0, "none": 0,
        }
        for row in rows:
            key = row[0] if row[0] is not None else "none"
            counts[key] = counts.get(key, 0) + row[1]
        return counts

    # ------------------------------------------------------------------
    # Threat Signals
    # ------------------------------------------------------------------

    async def save_signal(self, signal: ThreatSignal) -> ThreatSignal:
        orm = ThreatSignalORM(
            id=str(signal.id),
            document_id=str(signal.document_id),
            signal_type=signal.signal_type,
            confidence=signal.confidence,
            severity=signal.severity,
            explanation=signal.explanation,
            dual_use_warning=int(signal.dual_use_warning),
            requires_review=int(signal.requires_review),
            created_at=signal.created_at,
        )
        orm.indicators = signal.indicators
        self._session.add(orm)
        await self._session.commit()
        return signal

    async def list_signals(
        self,
        *,
        severity: str | None = None,
        signal_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ThreatSignal]:
        q = select(ThreatSignalORM).order_by(ThreatSignalORM.created_at.desc())
        if severity:
            q = q.where(ThreatSignalORM.severity == severity)
        if signal_type:
            q = q.where(ThreatSignalORM.signal_type == signal_type)
        q = q.limit(limit).offset(offset)
        result = await self._session.execute(q)
        return [self._signal_to_domain(row) for row in result.scalars().all()]

    async def get_signals_for_document(self, document_id: UUID) -> list[ThreatSignal]:
        result = await self._session.execute(
            select(ThreatSignalORM)
            .where(ThreatSignalORM.document_id == str(document_id))
            .order_by(ThreatSignalORM.confidence.desc())
        )
        return [self._signal_to_domain(row) for row in result.scalars().all()]

    async def count_signals(self) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(ThreatSignalORM)
        )
        return result.scalar_one()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _to_domain(self, orm: DocumentORM) -> RawDocument:
        return RawDocument(
            id=UUID(orm.id),
            title=orm.title,
            abstract=orm.abstract,
            source=orm.source,
            external_id=orm.external_id,
            authors=orm.authors,
            published_date=orm.published_date,
            url=orm.url,
            language=orm.language,
            domain=orm.domain,
            keywords=orm.keywords,
            metadata=orm.extra_metadata,
            ingested_at=orm.ingested_at,
            dual_use_risk=orm.dual_use_risk,
        )

    def _signal_to_domain(self, orm: ThreatSignalORM) -> ThreatSignal:
        return ThreatSignal(
            id=UUID(orm.id),
            document_id=UUID(orm.document_id),
            signal_type=orm.signal_type,
            confidence=orm.confidence,
            severity=orm.severity,
            indicators=orm.indicators,
            explanation=orm.explanation,
            dual_use_warning=bool(orm.dual_use_warning),
            requires_review=bool(orm.requires_review),
            created_at=orm.created_at,
        )
