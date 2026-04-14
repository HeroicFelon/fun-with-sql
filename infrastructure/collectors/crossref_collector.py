"""
CrossRef Collector

Queries the CrossRef REST API (https://api.crossref.org/) for scholarly
works.  No authentication is required; a polite pool mailto header is
sent to avoid rate-limiting.

API reference: https://github.com/CrossRef/rest-api-doc
"""
import logging
from datetime import datetime

import httpx

from domain.osint_entities import RawDocument
from domain.osint_interfaces import DocumentCollectorPort

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.crossref.org/works"
# Identify ourselves to CrossRef's polite pool (reduces risk of throttling)
_MAILTO = "osint-research-lab@example.com"


def _extract_date(date_parts: list | None) -> datetime | None:
    if not date_parts:
        return None
    parts = date_parts[0] if isinstance(date_parts[0], list) else date_parts
    try:
        year = int(parts[0]) if len(parts) > 0 else None
        month = int(parts[1]) if len(parts) > 1 else 1
        day = int(parts[2]) if len(parts) > 2 else 1
        if year:
            return datetime(year, month, day)
    except (ValueError, IndexError, TypeError):
        pass
    return None


def _extract_abstract(item: dict) -> str:
    """CrossRef often returns JATS-XML snippets in abstract fields."""
    raw = item.get("abstract", "")
    if not raw:
        return ""
    # Strip simple XML/JATS tags without pulling in an XML parser
    import re
    return re.sub(r"<[^>]+>", " ", raw).strip()


class CrossRefCollector(DocumentCollectorPort):
    """Fetches scholarly works from the CrossRef REST API."""

    source_name = "crossref"

    def collect(self, query: str, max_results: int = 20) -> list[RawDocument]:
        params = {
            "query": query,
            "rows": min(max_results, 100),
            "select": (
                "DOI,title,abstract,author,published,URL,"
                "container-title,subject,type,funder"
            ),
            "mailto": _MAILTO,
        }
        try:
            response = httpx.get(_BASE_URL, params=params, timeout=30)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("CrossRef API request failed: %s", exc)
            return []

        try:
            data = response.json()
        except Exception as exc:
            logger.error("Failed to parse CrossRef JSON: %s", exc)
            return []

        items = data.get("message", {}).get("items", [])
        documents: list[RawDocument] = []
        for item in items:
            doc = self._parse_item(item)
            if doc:
                documents.append(doc)
        return documents

    def _parse_item(self, item: dict) -> RawDocument | None:
        doi = item.get("DOI", "").strip()
        if not doi:
            return None

        titles = item.get("title", [])
        title = titles[0].strip() if titles else ""
        if not title:
            return None

        abstract = _extract_abstract(item)

        # Authors: prefer family + given, fall back to name
        authors: list[str] = []
        for a in item.get("author", []):
            if "family" in a:
                name = f"{a.get('given', '')} {a['family']}".strip()
            else:
                name = a.get("name", "").strip()
            if name:
                authors.append(name)

        # Published date — prefer "published" over "created"
        pub_raw = item.get("published", item.get("created", {}))
        published_date = _extract_date(pub_raw.get("date-parts"))

        url = item.get("URL") or f"https://doi.org/{doi}"

        # Subject / keyword list
        subjects = item.get("subject", [])

        # Container (journal) title
        container = item.get("container-title", [])
        journal = container[0] if container else ""

        # Funders
        funders = [
            f.get("name", "") for f in item.get("funder", []) if f.get("name")
        ]

        return RawDocument(
            title=title,
            abstract=abstract,
            source="crossref",
            external_id=doi,
            authors=authors,
            published_date=published_date,
            url=url,
            language="en",
            domain=None,  # classified later by the NLP pipeline
            keywords=subjects,
            metadata={"journal": journal, "funders": funders, "type": item.get("type", "")},
        )
