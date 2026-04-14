"""
Dual-Use Keyword Classifier

Phase-1 threat intelligence engine.  Uses a curated keyword dictionary
organised by risk domain to score documents for dual-use potential.

Design notes
------------
- **Transparency**: every indicator that triggered a signal is stored so
  analysts can quickly verify or dismiss it.
- **Ethics guardrails**: the classifier only produces risk *signals* for
  analyst review — it does NOT make automated enforcement decisions.
  High-severity signals are flagged ``requires_review=True`` to ensure a
  human is always in the loop.
- **Extensibility**: add new domains by extending ``DUAL_USE_KEYWORD_DB``
  without touching any other code.

Severity thresholds (keyword match count):
  critical  ≥ 8 high-weight matches
  high      ≥ 4
  medium    ≥ 2
  low       ≥ 1
"""
from __future__ import annotations

import logging
import re

from domain.osint_entities import RawDocument, ThreatSignal
from domain.osint_interfaces import DualUseClassifierPort

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Keyword database
# Each domain maps to a dict of keyword → weight (1 = normal, 2 = high risk)
# ---------------------------------------------------------------------------

DUAL_USE_KEYWORD_DB: dict[str, dict[str, int]] = {
    "biological": {
        # Pathogens and dangerous organisms
        "anthrax": 2, "bacillus anthracis": 2, "smallpox": 2, "variola": 2,
        "ebola": 2, "marburg": 2, "plague": 2, "yersinia pestis": 2,
        "botulinum": 2, "ricin": 2, "botulinum toxin": 2,
        # Gain-of-function and enhancement
        "gain of function": 2, "enhanced transmissibility": 2,
        "increased virulence": 2, "airborne transmission": 2,
        "pandemic pathogen": 2, "potential pandemic pathogen": 2,
        # Delivery and weaponisation
        "aerosolisation": 2, "aerosol dispersion": 2,
        "biological weapon": 2, "bioweapon": 2, "bio-weapon": 2,
        "biological warfare": 2, "dual use research of concern": 2,
        "DURC": 2,
        # Genetic manipulation
        "gene editing": 1, "CRISPR": 1, "synthetic biology": 1,
        "genetic engineering": 1, "recombinant": 1, "chimeric": 1,
        "select agent": 2, "toxin production": 2,
    },
    "chemical": {
        "nerve agent": 2, "chemical weapon": 2, "chemical warfare": 2,
        "sarin": 2, "VX gas": 2, "novichok": 2, "mustard gas": 2,
        "chlorine gas": 2, "phosgene": 2,
        "organophosphate": 1, "acetylcholinesterase inhibitor": 1,
        "toxic industrial chemical": 1, "TIC": 1,
        "precursor chemical": 1, "CWC": 1,
    },
    "nuclear": {
        "uranium enrichment": 2, "highly enriched uranium": 2, "HEU": 2,
        "plutonium": 2, "nuclear weapon": 2, "nuclear warhead": 2,
        "fissile material": 2, "criticality": 2,
        "dirty bomb": 2, "radiological weapon": 2, "radiological dispersal": 2,
        "nuclear proliferation": 2, "NNWS": 1,
        "centrifuge cascade": 2, "implosion lens": 2,
    },
    "cyber": {
        "malware": 1, "ransomware": 1, "trojan": 1, "rootkit": 1,
        "zero-day": 2, "zero day exploit": 2, "remote code execution": 2,
        "RCE": 1, "privilege escalation": 1, "backdoor": 2,
        "command and control": 1, "C2 infrastructure": 1,
        "cyber weapon": 2, "offensive cyber": 2,
        "industrial control system attack": 2, "ICS attack": 2,
        "SCADA exploit": 2, "critical infrastructure attack": 2,
        "nation state attack": 2, "APT": 1,
    },
    "autonomous_weapons": {
        "lethal autonomous weapon": 2, "autonomous weapon system": 2,
        "killer robot": 2, "autonomous lethal": 2,
        "drone swarm": 2, "swarm attack": 2,
        "loitering munition": 2, "autonomous loitering": 2,
        "autonomous targeting": 2, "target acquisition": 1,
        "fire and forget": 1, "unmanned combat": 1,
        "human out of the loop": 2, "fully autonomous": 1,
        "beyond visual range": 1, "BVR": 1,
        "hypersonic glide vehicle": 2, "hypersonic weapon": 2,
    },
}

# Severity thresholds (weighted score)
_THRESHOLDS = [
    ("critical", 8),
    ("high", 4),
    ("medium", 2),
    ("low", 1),
]

# Minimum confidence value returned for any triggered signal.
# Without this floor, very low-weight single matches would report 0 confidence,
# which would mislead analysts into thinking the signal is unfounded.
_MIN_CONFIDENCE = 0.05


def _weighted_score(text: str, keywords: dict[str, int]) -> tuple[int, list[str]]:
    """Return (total_weight, matched_keywords) for *text*."""
    text_lower = text.lower()
    total = 0
    matched: list[str] = []
    for kw, weight in keywords.items():
        pattern = r"\b" + re.escape(kw.lower()) + r"\b"
        if re.search(pattern, text_lower):
            total += weight
            matched.append(kw)
    return total, matched


def _score_to_severity(score: int) -> str | None:
    for severity, threshold in _THRESHOLDS:
        if score >= threshold:
            return severity
    return None


def _confidence(score: int, max_possible: int) -> float:
    if max_possible == 0:
        return 0.0
    raw = min(score / max_possible, 1.0)
    # Apply a simple sigmoid-like squash so very low scores stay near 0
    return round(max(_MIN_CONFIDENCE, raw) if score >= 1 else 0.0, 3)


class KeywordDualUseClassifier(DualUseClassifierPort):
    """
    Keyword-based dual-use risk classifier.

    For each risk domain, it scores the concatenated title + abstract
    against the keyword dictionary.  A :class:`ThreatSignal` is emitted for
    every domain that reaches the minimum threshold.

    **Limitations (known and accepted for Phase 1)**
    - Recall will be low for novel terminology not yet in the dictionary.
    - Precision may be low for benign papers that use domain jargon without
      dual-use intent (e.g. a paper *about* defending against malware).
    - All signals are marked ``requires_review=True`` for high/critical
      severity so a human analyst always makes the final determination.
    """

    def classify(self, doc: RawDocument) -> list[ThreatSignal]:
        search_text = f"{doc.title} {doc.abstract}"
        signals: list[ThreatSignal] = []

        for domain, keyword_dict in DUAL_USE_KEYWORD_DB.items():
            score, matched = _weighted_score(search_text, keyword_dict)
            severity = _score_to_severity(score)
            if severity is None:
                continue

            max_possible = sum(keyword_dict.values())
            confidence = _confidence(score, max_possible)

            is_high_risk = severity in ("high", "critical")

            explanation = (
                f"Document matched {len(matched)} {domain} dual-use indicator(s) "
                f"(weighted score {score}). "
                f"Matched terms: {', '.join(matched[:10])}."
                + (" ⚠ Requires human review before action." if is_high_risk else "")
            )

            signal = ThreatSignal(
                document_id=doc.id,
                signal_type=domain,
                confidence=confidence,
                severity=severity,
                indicators=matched,
                explanation=explanation,
                dual_use_warning=True,
                requires_review=is_high_risk,
            )
            signals.append(signal)
            logger.debug(
                "Signal generated: doc=%s domain=%s severity=%s confidence=%.3f",
                doc.external_id, domain, severity, confidence,
            )

        return signals
