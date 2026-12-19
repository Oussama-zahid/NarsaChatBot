"""Nettoyage du Markdown des fiches, détection simple de la langue et des salutations."""

import re
import unicodedata
from typing import Literal

Language = Literal["fr", "ar", "en"]

_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")
_TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{3,}")
_SPACES = re.compile(r"[ \t]+")
_WORDS = re.compile(r"\w+")

# Petits mots fréquents propres à chaque langue, pour distinguer l'anglais du français.
# Exclus car présents dans les deux langues : « a », « car », « on », « son », « fine »…
_ENGLISH_WORDS = frozenset(
    "the is are was how what which where when why who do does did can could should must my your "
    "i you we they it this that to of in for with from and or not have has need get hello hi thanks thank".split()
)
_FRENCH_WORDS = frozenset(
    "le la les un une des du de est sont comment quel quelle quels quelles quand pourquoi qui que quoi "
    "mon ma mes je tu nous vous ils elle il pour avec dans sur et ou pas faut dois peut puis bonjour merci".split()
)

# Mots de salutation, de remerciement et de politesse (français, arabe, anglais, darija en
# lettres latines). Un message composé uniquement de ces mots n'est pas une question.
_SMALL_TALK_WORDS = frozenset(
    """
    bonjour bonsoir salut coucou allo merci beaucoup bien bonne journee soiree au revoir a bientot
    ca va comment vas tu vous allez et toi ok okay daccord d accord super parfait pour ton votre aide
    hello hi hey thanks thank you very much good morning evening bye goodbye how are fine
    salam slm salamo alaikoum alikoum aleykoum labas chokran choukran shukran
    مرحبا اهلا أهلا السلام عليكم سلام شكرا جزيلا صباح مساء الخير النور كيف حالك حالكم بخير
    """.split()
)


def is_small_talk(text: str) -> bool:
    """Vrai pour « Bonjour », « Merci beaucoup ! », « مرحبا، كيف حالك؟ » : rien à chercher.

    Une vraie question contient au moins un autre mot (« Bonjour, comment renouveler mon
    permis ? ») et suit le chemin normal. Les accents et signes diacritiques sont ignorés.
    """
    decomposed = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    words = _WORDS.findall(plain)
    return bool(words) and all(word in _SMALL_TALK_WORDS for word in words)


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
    """Arabe si une bonne part des lettres est en alphabet arabe ; sinon anglais ou français.

    Volontairement simple, sans modèle de langue : on compte les petits mots propres à
    chaque langue (« the », « is », « how » contre « le », « est », « comment »). En cas
    de doute, français. Le Backend peut imposer la langue (`language` dans la requête).
    """
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return "fr"
    arabic = sum(1 for char in letters if "؀" <= char <= "ۿ")
    if arabic / len(letters) > 0.3:
        return "ar"
    words = _WORDS.findall(text.lower())
    english = sum(word in _ENGLISH_WORDS for word in words)
    french = sum(word in _FRENCH_WORDS for word in words)
    return "en" if english > french else "fr"
