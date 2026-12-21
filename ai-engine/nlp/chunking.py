"""Découpage d'un document de la base de connaissances en passages courts, prêts à être indexés.

Deux niveaux :
1. les sections de la grille des fiches (Résumé, Conditions, Pièces à fournir, Frais…) ;
2. dans chaque section, des fenêtres d'au plus `max_words` mots, coupées entre deux
   phrases ou deux éléments de liste.

Pourquoi des passages de 100 mots : assez longs pour garder leur contexte, assez courts pour
qu'un passage traite d'un seul point (une condition, un tarif). 100 mots donnent de meilleurs
résultats que 50 ou 150 sur le jeu d'évaluation (voir evaluation/README.md). Le modèle
d'embeddings lit jusqu'à 512 tokens : aucun passage n'est tronqué.
"""

import re
from dataclasses import dataclass, replace

from nlp.intent import detect_themes
from nlp.text import first_url, to_plain_text

# À incrémenter quand le découpage ou le texte indexé change : l'index sera reconstruit
CHUNKER_VERSION = 9
DEFAULT_MAX_WORDS = 100
# Section qui résume toute la fiche : la réponse directe, placée avant les détails (rag/answer.py)
SUMMARY_SECTION = "Résumé"
# Une dernière fenêtre plus courte (ex. « [Officiel] » seul) est rattachée à la précédente
_MIN_WORDS = 8

# Début de section : « **Conditions.** », « *Résumé.* », « **Étapes en ligne** (…) : »,
# mais pas une étiquette de preuve comme « **[Officiel]** ».
_SECTION_LABEL = re.compile(r"^(\*\*|\*)(?!\[)([^*\n]+?)\1")
# Sections non indexées : la liste des liens consultés, et l'exemple (une situation
# inventée pour illustrer la fiche, affichée avec la réponse mais qui n'est pas une source)
_SKIPPED_SECTIONS = ("Sources", "Exemple")
# Fin de phrase : ponctuation après une lettre (pas « 1. » ni « art. 38 »), puis une majuscule
_SENTENCE_END = re.compile(r"(?<=[A-Za-zÀ-ÿ)»\]%][.!?])\s+(?=[A-ZÀ-ÖØ-Ý«])")
# Adresse web, avec ses parenthèses éventuelles : « (https://khadamatnarsa.ma/fr) »
_URL = re.compile(r"\(?https?://[^\s)]+\)?")
_DOUBLE_SPACES = re.compile(r" {2,}")


@dataclass(frozen=True)
class Passage:
    id: str  # « G1-3 » : 3e passage du document G1
    position: int  # rang dans le document (3), pour réafficher les passages dans l'ordre de lecture
    document_id: str
    document_label: str  # « Fiche G1 — Renouvellement du permis… », affiché comme source
    titre: str
    section: str
    text: str  # extrait en texte brut, renvoyé dans les sources
    url: str | None  # lien cité dans la section, sinon première source du document
    # Titre traduit (« نظير الرخصة / Duplicate licence ») : rapproche les questions en arabe
    # et en anglais de fiches écrites en français. Indexé, jamais affiché.
    translated_titles: str = ""
    # Résumé de la fiche en arabe : indexé à la place du texte, dans un passage jumeau du premier
    # passage du Résumé (même section, même extrait affiché). Une question en arabe trouve ainsi
    # la réponse directe de la fiche, sans changer le vecteur des passages en français.
    translated_summary: str = ""
    # Sujets traités par le passage lui-même (section et texte, sans le titre de la fiche) :
    # « téléphone », « sanctions »… Voir nlp/intent.py.
    themes: tuple[str, ...] = ()

    def embedding_text(self) -> str:
        """Texte réellement indexé : le titre (et ses traductions) et la section situent le passage.

        Les adresses web sont retirées : elles consomment beaucoup de tokens sans rien
        apporter au sens. Elles restent dans l'extrait affiché (`text`).
        """
        # Présentations et registre : la section est le titre lui-même, inutile de le répéter
        titre = f"{self.titre} ({self.translated_titles})" if self.translated_titles else self.titre
        context = titre if self.section == self.titre else f"{titre}. {self.section}"
        return _DOUBLE_SPACES.sub(" ", _URL.sub("", f"{context}. {self.translated_summary or self.text}"))


def chunk_document(
    document_id: str,
    document_label: str,
    titre: str,
    body: str,
    default_url: str | None,
    max_words: int = DEFAULT_MAX_WORDS,
    *,
    translated_titles: str = "",
    translated_summary: str = "",
) -> list[Passage]:
    passages: list[Passage] = []
    for section, markdown in split_sections(body, default_label=titre):
        if section.startswith(_SKIPPED_SECTIONS):
            continue
        url = first_url(markdown) or default_url
        for window in _windows(_units(to_plain_text(markdown)), max_words):
            position = len(passages) + 1
            passages.append(
                Passage(
                    id=f"{document_id}-{position}",
                    position=position,
                    document_id=document_id,
                    document_label=document_label,
                    titre=titre,
                    section=section,
                    text=window,
                    url=url,
                    translated_titles=translated_titles,
                    themes=detect_themes(f"{section}. {window}"),
                )
            )
    summary = next((passage for passage in passages if passage.section == SUMMARY_SECTION), None)
    if summary and translated_summary:
        passages.append(replace(summary, id=f"{document_id}-ar", translated_summary=translated_summary))
    return passages


def split_sections(body: str, default_label: str) -> list[tuple[str, str]]:
    """Regroupe les blocs (séparés par une ligne vide) sous le dernier intitulé rencontré.

    Renvoie des couples (intitulé, Markdown de la section sans son intitulé). Sert au
    découpage en passages et à l'affichage des sections citées dans les réponses.
    """
    sections: list[tuple[str, str]] = []
    label, blocks = default_label, []
    for block in re.split(r"\n\s*\n", body.strip()):
        block = block.strip()
        heading = None
        if block.startswith("#"):
            first_line, _, block = block.partition("\n")
            heading = first_line.lstrip("#").strip()
        elif match := _SECTION_LABEL.match(block):
            heading = match.group(2).strip().rstrip(".").strip()
            block = block[match.end() :].strip()
        if heading is not None:
            if blocks:
                sections.append((label, "\n\n".join(blocks)))
            label, blocks = heading, []
        if block:
            blocks.append(block)
    if blocks:
        sections.append((label, "\n\n".join(blocks)))
    return sections


def _units(text: str) -> list[str]:
    """Unités insécables : éléments de liste et phrases."""
    units: list[str] = []
    for line in text.splitlines():
        units.extend(part.strip() for part in _SENTENCE_END.split(line) if part.strip())
    return units


def _windows(units: list[str], max_words: int) -> list[str]:
    """Assemble les unités en fenêtres d'au plus `max_words` mots."""
    windows: list[str] = []
    current: list[str] = []
    count = 0
    for unit in units:
        words = unit.split()
        # Une phrase plus longue que la fenêtre est coupée, faute de mieux
        pieces = [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]
        for piece in pieces:
            size = len(piece.split())
            if current and count + size > max_words:
                windows.append("\n".join(current))
                current, count = [], 0
            current.append(piece)
            count += size
    if current:
        if windows and count < _MIN_WORDS:
            windows[-1] += "\n" + "\n".join(current)
        else:
            windows.append("\n".join(current))
    return windows
