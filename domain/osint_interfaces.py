"""
OSINT Intelligence Lab — Domain Ports (Interfaces)

Abstract base classes that define *what* each adapter must do, with no
coupling to any concrete technology (HTTP, SQL, spaCy, …).
"""
from abc import ABC, abstractmethod
from uuid import UUID

from domain.osint_entities import RawDocument, ThreatSignal


# ---------------------------------------------------------------------------
# Collector plugin interface
# ---------------------------------------------------------------------------

class DocumentCollectorPort(ABC):
    """
    Plugin interface for open-data source connectors.

    Every connector (arXiv, CrossRef, patent offices, CTI feeds, …)
    implements this single method and is registered under a unique
    ``source_name``.  The ingestion use-case calls each registered collector
    and merges the results.
    """

    #: Unique identifier for this data source (e.g. "arxiv", "crossref").
    source_name: str = ""

    @abstractmethod
    def collect(self, query: str, max_results: int = 20) -> list[RawDocument]:
        """Fetch documents matching *query* from the data source."""
        ...


# ---------------------------------------------------------------------------
# Repository interface
# ---------------------------------------------------------------------------

class DocumentRepositoryPort(ABC):
    """Async persistence port for :class:`RawDocument` and :class:`ThreatSignal`."""

    # ---- Documents ---------------------------------------------------------

    @abstractmethod
    async def save_document(self, doc: RawDocument) -> RawDocument:
        """Persist a new document; raise if external_id+source already exists."""
        ...

    @abstractmethod
    async def get_document_by_id(self, doc_id: UUID) -> RawDocument | None: ...

    @abstractmethod
    async def get_document_by_external_id(
        self, source: str, external_id: str
    ) -> RawDocument | None: ...

    @abstractmethod
    async def list_documents(
        self,
        *,
        source: str | None = None,
        domain: str | None = None,
        severity: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[RawDocument]: ...

    @abstractmethod
    async def update_document(self, doc: RawDocument) -> RawDocument: ...

    @abstractmethod
    async def count_documents(self) -> int: ...

    @abstractmethod
    async def count_documents_by_severity(self) -> dict[str, int]:
        """Return a mapping of dual_use_risk label → document count."""
        ...

    # ---- Threat Signals ----------------------------------------------------

    @abstractmethod
    async def save_signal(self, signal: ThreatSignal) -> ThreatSignal: ...

    @abstractmethod
    async def list_signals(
        self,
        *,
        severity: str | None = None,
        signal_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ThreatSignal]: ...

    @abstractmethod
    async def get_signals_for_document(
        self, document_id: UUID
    ) -> list[ThreatSignal]: ...

    @abstractmethod
    async def count_signals(self) -> int: ...


# ---------------------------------------------------------------------------
# Classifier interface
# ---------------------------------------------------------------------------

class DualUseClassifierPort(ABC):
    """
    Port for the Threat Intelligence Engine's dual-use classifier.

    Implementations may range from simple keyword matching (default) to
    full ML classifiers or LLM-assisted scoring.
    """

    @abstractmethod
    def classify(self, doc: RawDocument) -> list[ThreatSignal]:
        """
        Analyse *doc* and return zero or more :class:`ThreatSignal` objects.

        An empty list means no risk signals were detected at this confidence
        threshold.  The caller is responsible for persisting the signals.
        """
        ...
