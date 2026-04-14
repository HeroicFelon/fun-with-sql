"""
arXiv Collector

Queries the arXiv Atom feed API (no authentication required).
Returns :class:`RawDocument` instances normalised from the feed entries.

API reference: https://arxiv.org/help/api/
"""
import logging
import xml.etree.ElementTree as ET
from datetime import datetime

import httpx

from domain.osint_entities import RawDocument
from domain.osint_interfaces import DocumentCollectorPort

logger = logging.getLogger(__name__)

_BASE_URL = "http://export.arxiv.org/api/query"
_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}

# arXiv subject categories mapped to our internal domain labels
_CATEGORY_TO_DOMAIN: dict[str, str] = {
    "q-bio": "biology",
    "cs.CR": "cyber",
    "cs.AI": "ai_ml",
    "cs.RO": "robotics",
    "cond-mat": "advanced_materials",
    "physics": "physics",
    "eess": "electronics",
    "math": "mathematics",
    "quant-ph": "quantum",
    "nucl": "nuclear",
    "hep": "high_energy_physics",
}


def _detect_domain(categories: list[str]) -> str | None:
    for cat in categories:
        for prefix, domain in _CATEGORY_TO_DOMAIN.items():
            if cat.startswith(prefix):
                return domain
    return None


def _parse_date(date_str: str) -> datetime | None:
    if not date_str:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(date_str[:19], fmt[:len(date_str[:19])])
            return dt
        except ValueError:
            continue
    return None


class ArxivCollector(DocumentCollectorPort):
    """Fetches preprints from the arXiv Atom API."""

    source_name = "arxiv"

    def collect(self, query: str, max_results: int = 20) -> list[RawDocument]:
        params = {
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": max_results,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        try:
            response = httpx.get(_BASE_URL, params=params, timeout=30)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("arXiv API request failed: %s", exc)
            return []

        return self._parse_feed(response.text)

    def _parse_feed(self, xml_text: str) -> list[RawDocument]:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            logger.error("Failed to parse arXiv Atom feed: %s", exc)
            return []

        documents: list[RawDocument] = []
        for entry in root.findall("atom:entry", _NS):
            doc = self._parse_entry(entry)
            if doc:
                documents.append(doc)
        return documents

    def _parse_entry(self, entry: ET.Element) -> RawDocument | None:
        # arXiv ID — strip the URL prefix
        id_el = entry.find("atom:id", _NS)
        if id_el is None or not id_el.text:
            return None
        arxiv_id = id_el.text.strip().split("/abs/")[-1]

        title_el = entry.find("atom:title", _NS)
        title = (title_el.text or "").strip().replace("\n", " ") if title_el is not None else ""

        summary_el = entry.find("atom:summary", _NS)
        abstract = (summary_el.text or "").strip() if summary_el is not None else ""

        # Authors
        authors = [
            (name.text or "").strip()
            for author in entry.findall("atom:author", _NS)
            for name in [author.find("atom:name", _NS)]
            if name is not None and name.text
        ]

        # Published date
        pub_el = entry.find("atom:published", _NS)
        published_date = _parse_date((pub_el.text or "").strip()) if pub_el is not None else None

        # Primary URL
        url = None
        for link in entry.findall("atom:link", _NS):
            if link.get("rel") == "alternate" or link.get("type") == "text/html":
                url = link.get("href")
                break

        # Categories
        categories = [
            cat.get("term", "")
            for cat in entry.findall("atom:category", _NS)
        ]
        domain = _detect_domain(categories)

        # DOI (optional)
        doi_el = entry.find("arxiv:doi", _NS)
        doi = doi_el.text.strip() if doi_el is not None and doi_el.text else None

        return RawDocument(
            title=title,
            abstract=abstract,
            source="arxiv",
            external_id=arxiv_id,
            authors=authors,
            published_date=published_date,
            url=url or f"https://arxiv.org/abs/{arxiv_id}",
            language="en",
            domain=domain,
            keywords=categories,
            metadata={"doi": doi, "categories": categories},
        )
