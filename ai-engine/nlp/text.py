"""Nettoyage du Markdown des fiches et détection simple de la langue d'une question."""

import re
from typing import Literal

Language = Literal["fr", "ar", "en"]

_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")
_TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{3,}")
_SPACES = re.compile(r"[ \t]+")


def first_url(markdown: str) -> str | None:
    """Premier lien Markdown du texte : la source citée pour ce passage."""
    match = _LINK.search(markdown)
    return match.group(2) if match else None


def to_plain_text(markdown: str) -> str:
    """Texte lisible sans syntaxe Markdown.

    Les liens gardent leur texte (l'URL est conservée à part, voir `first_url`).
    Les étiquettes de preuve comme [Officiel] sont gardées : elles disent ce que
    le chatbot a le droit d'affirmer (voir knowledge/README.md).
    Chaque ligne de tableau reprend les en-têtes de colonnes, pour rester
    compréhensible seule une fois le tableau découpé en passages.
    """
    lines: list[str] = []
    header: list[str] | None = None
    for raw_line in markdown.splitlines():
        line = _ITALIC.sub(r"\1", _BOLD.sub(r"\1", _LINK.sub(r"\1", raw_line))).strip()
        if not line.startswith("|"):
            header = None
            lines.append(_SPACES.sub(" ", line))
        elif _TABLE_SEPARATOR.match(line):
            continue  # ligne |---|---| sous les en-têtes
        elif header is None:
            header = _cells(line)  # première ligne du tableau : les en-têtes
        else:
            lines.append(_table_row(header, _cells(line)))
    return "\n".join(line for line in lines if line)


def _cells(line: str) -> list[str]:
    return [_SPACES.sub(" ", cell.strip()) for cell in line.strip("|").split("|")]


def _table_row(header: list[str], cells: list[str]) -> str:
    """« | Véhicule léger | 200 DH | 70 DH | »
    → « Véhicule léger — Visite : 200 DH ; Visite complémentaire : 70 DH »."""
    details = " ; ".join(f"{name} : {value}" for name, value in zip(header[1:], cells[1:], strict=False) if value)
    return f"{cells[0]} — {details}" if details else cells[0]


def detect_language(text: str) -> Language:
    """Arabe si une bonne part des lettres est en alphabet arabe, sinon français.

    Volontairement simple : sans modèle de langue, on ne distingue pas l'anglais du
    français. Le Backend peut préciser la langue (`language` dans la requête).
    """
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return "fr"
    arabic = sum(1 for char in letters if "؀" <= char <= "ۿ")
    return "ar" if arabic / len(letters) > 0.3 else "fr"
