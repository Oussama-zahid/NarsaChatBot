"""Lexique des sigles et des termes juridiques (knowledge/glossaire.yml).

Sous une réponse, on explique les termes qu'elle contient (« ATF », « mutation »,
« décret »…), dans la langue de la réponse : un usager sans connaissances juridiques
peut la comprendre sans chercher ailleurs.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from nlp.text import Language, fold

# Au-delà, le lexique prendrait plus de place que la réponse
MAX_TERMS = 3
# Lien Markdown, « [Loi 52-05 consolidée, art. 219](https://…) » : dans une fiche, c'est la
# citation d'une source, pas le contenu de la réponse. Le lexique explique le contenu.
_LINK = re.compile(r"\[[^\]]*\]\([^)]*\)")


@dataclass(frozen=True)
class Term:
    label: str  # tel qu'affiché dans le lexique : « ATF », « Mutation »
    definitions: dict[str, str]  # langue → définition ; le français sert à défaut
    acronyms: re.Pattern[str] | None  # sigles : casse respectée (« AT » mais pas « at »)
    words: re.Pattern[str] | None  # mots : sans casse ni accents

    def position(self, text: str, folded: str) -> int | None:
        """Position de la première occurrence du terme dans le texte, None s'il n'y est pas."""
        found = [
            match.start()
            for pattern, haystack in ((self.acronyms, text), (self.words, folded))
            if pattern and (match := pattern.search(haystack))
        ]
        return min(found) if found else None


def load_glossary(path: Path) -> list[Term]:
    """Lexique du fichier YAML ; vide si le fichier n'existe pas."""
    if not path.is_file():
        return []
    return [_term(entry) for entry in yaml.safe_load(path.read_text(encoding="utf-8")) or []]


def find_terms(text: str, glossary: list[Term], language: Language) -> list[tuple[str, str]]:
    """(terme, définition) des termes présents dans le texte hors liens, dans leur ordre d'apparition."""
    text = _LINK.sub("", text)
    folded = fold(text)
    found = [(position, term) for term in glossary if (position := term.position(text, folded)) is not None]
    found.sort(key=lambda item: item[0])
    return [(term.label, term.definitions.get(language) or term.definitions["fr"]) for _, term in found[:MAX_TERMS]]


def _term(entry: dict) -> Term:
    forms = [str(form) for form in entry.get("formes") or [entry["terme"]]]
    acronyms = [form for form in forms if form.isupper()]
    words = [fold(form) for form in forms if not form.isupper()]
    return Term(
        label=str(entry["terme"]),
        definitions={language: str(entry[language]) for language in ("fr", "ar", "en") if entry.get(language)},
        acronyms=_whole_words(acronyms),
        words=_whole_words(words),
    )


def _whole_words(forms: list[str]) -> re.Pattern[str] | None:
    if not forms:
        return None
    # Les plus longues d'abord : « mise en fourrière » avant « fourrière »
    alternatives = "|".join(re.escape(form) for form in sorted(forms, key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)")
