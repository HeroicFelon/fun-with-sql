"""
Collector base class and registry.

Every data-source connector inherits from :class:`DocumentCollectorPort` and
is registered with :class:`CollectorRegistry`.  The ingestion use-case
resolves collectors by name, so new sources can be added without touching any
existing code.
"""
from domain.osint_interfaces import DocumentCollectorPort


class CollectorRegistry:
    """Simple name → collector mapping."""

    _registry: dict[str, DocumentCollectorPort] = {}

    @classmethod
    def register(cls, collector: DocumentCollectorPort) -> None:
        cls._registry[collector.source_name] = collector

    @classmethod
    def get(cls, source_name: str) -> DocumentCollectorPort:
        try:
            return cls._registry[source_name]
        except KeyError:
            available = ", ".join(cls._registry) or "(none registered)"
            raise ValueError(
                f"Unknown collector '{source_name}'. Available: {available}"
            )

    @classmethod
    def all(cls) -> list[DocumentCollectorPort]:
        return list(cls._registry.values())

    @classmethod
    def names(cls) -> list[str]:
        return list(cls._registry.keys())
