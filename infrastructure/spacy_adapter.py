import spacy

from domain.entities import NamedEntity
from domain.interfaces import NERPort


class SpacyNERAdapter(NERPort):
    """CPU-based NER using a spaCy pipeline. Load once per process."""

    def __init__(self, model: str = "en_core_web_sm") -> None:
        try:
            self._nlp = spacy.load(model)
        except OSError as e:
            raise RuntimeError(
                f"spaCy model '{model}' not found. "
                f"Run: python -m spacy download {model}"
            ) from e

    def extract(self, text: str) -> list[NamedEntity]:
        doc = self._nlp(text)
        return [
            NamedEntity(
                text=ent.text,
                label=ent.label_,
                start_char=ent.start_char,
                end_char=ent.end_char,
            )
            for ent in doc.ents
        ]
