"""Ce que la réponse extractive montre d'une fiche, en plus des passages cités.

- le Markdown de chaque section, pour reprendre les lignes citées avec leur mise en forme ;
- la section « Exemple » (une situation concrète), affichée sans être indexée ;
- les sources, les officielles d'abord, avec leur date de consultation.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlparse

from nlp.chunking import split_sections
from rag.knowledge import Document

EXAMPLE_SECTION = "Exemple"
# Sites de la NARSA et de l'État marocain ; tout domaine en .gov.ma l'est aussi
_OFFICIAL_HOSTS = (
    "narsa.ma",
    "khadamatnarsa.ma",
    "narsa-securiteroutiere.ma",
    "asknarsa.ma",
    "maroc.ma",
    "idarati.ma",
    "acaps.ma",
)
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")

Link = tuple[str, str]  # (libellé, adresse)


@dataclass(frozen=True)
class FicheText:
    sections: dict[str, str]  # intitulé → Markdown de la section, sans son intitulé
    example: str  # Markdown de la section « Exemple », vide si la fiche n'en a pas
    official_sources: tuple[Link, ...]
    other_sources: tuple[Link, ...]
    consulted: str  # date de consultation des sources (AAAA-MM-JJ), vide si inconnue
    summary_ar: str = ""  # Résumé en arabe (en-tête `resume_ar`), vide si la fiche n'en a pas


def is_official(url: str) -> bool:
    host = (urlparse(url).hostname or "").removeprefix("www.")
    return host.endswith(".gov.ma") or any(host == name or host.endswith(f".{name}") for name in _OFFICIAL_HOSTS)


def build_fiche_texts(documents: Sequence[Document]) -> dict[str, FicheText]:
    return {document.id: _fiche_text(document) for document in documents}


def _fiche_text(document: Document) -> FicheText:
    sections = dict(split_sections(document.body, document.titre))
    listed = next((markdown for label, markdown in sections.items() if label.startswith("Sources")), "")
    # Liens de la section « Sources », sinon adresses de l'en-tête, nommées par leur site
    links = _LINK.findall(listed) or [(_site(url), url) for url in document.sources]
    by_url: dict[str, str] = {}
    for label, url in links:
        by_url.setdefault(url, label)
    unique = [(label, url) for url, label in by_url.items()]
    return FicheText(
        sections=sections,
        example=sections.get(EXAMPLE_SECTION, ""),
        official_sources=tuple(link for link in unique if is_official(link[1])),
        other_sources=tuple(link for link in unique if not is_official(link[1])),
        consulted=document.consulte_le,
        summary_ar=document.resume_ar,
    )


def _site(url: str) -> str:
    return (urlparse(url).hostname or url).removeprefix("www.")
