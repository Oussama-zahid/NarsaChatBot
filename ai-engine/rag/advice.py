"""Conseils de prévention (knowledge/conseils.yml), affichés sous la réponse extractive.

Un conseil n'est pas une règle de droit : il est présenté comme un conseil, avec sa source
(l'OMS) et un lien, et seulement si la question porte sur son thème (« téléphone »,
« ceinture »…, voir nlp/intent.py).
"""

from dataclasses import dataclass
from pathlib import Path

import yaml

from nlp.text import Language

ADVICE_SOURCE = (
    "OMS – Road traffic injuries",
    "https://www.who.int/news-room/fact-sheets/detail/road-traffic-injuries",
)


@dataclass(frozen=True)
class Advice:
    theme: str
    texts: dict[str, str]  # langue → conseil ; le français sert à défaut

    def text(self, language: Language) -> str:
        return self.texts.get(language) or self.texts["fr"]


def load_advice(path: Path) -> list[Advice]:
    """Conseils du fichier YAML, dans son ordre ; vide si le fichier n'existe pas."""
    if not path.is_file():
        return []
    entries = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [
        Advice(str(entry["theme"]), {lang: str(entry[lang]) for lang in ("fr", "ar", "en") if entry.get(lang)})
        for entry in entries
    ]


def find_advice(themes: frozenset[str], advice: list[Advice]) -> Advice | None:
    """Premier conseil du fichier dont le thème est un sujet de la question."""
    return next((item for item in advice if item.theme in themes), None)
