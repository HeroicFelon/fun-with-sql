"""
Collector plugin package.

Import-time registration:  importing this package makes all built-in
collectors available through :func:`get_collector` and
:func:`list_collectors`.
"""
from infrastructure.collectors.base import CollectorRegistry, DocumentCollectorPort  # noqa: F401
from infrastructure.collectors.arxiv_collector import ArxivCollector
from infrastructure.collectors.crossref_collector import CrossRefCollector

# Register all built-in collectors
CollectorRegistry.register(ArxivCollector())
CollectorRegistry.register(CrossRefCollector())

__all__ = [
    "CollectorRegistry",
    "DocumentCollectorPort",
    "ArxivCollector",
    "CrossRefCollector",
]
