"""Mise en forme de la réponse à partir des passages retrouvés (mode « extractif »).

Sans modèle de langage, l'AI Engine ne rédige pas : il cite les passages les plus
pertinents, regroupés par fiche, avec leur étiquette de preuve ([Officiel]…). Il ne
peut donc rien inventer. La génération par Claude, qui reformulera ces passages,
viendra se brancher à la place de `compose_extractive_answer`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from nlp.chunking import Passage
from nlp.text import Language

# Au-delà, la réponse devient une liste difficile à lire
MAX_DOCUMENTS = 3
MAX_PASSAGES_PER_DOCUMENT = 2

_MESSAGES: dict[Language, dict[str, str]] = {
    "fr": {
        "intro": "Voici ce que disent les fiches de la base NARSA les plus proches de votre question :",
        "footer": (
            "Ces extraits sont cités tels quels. Les montants et les délais peuvent changer : "
            "vérifiez-les sur khadamatnarsa.ma avant toute démarche."
        ),
        "not_found": (
            "Je n'ai trouvé aucune information fiable sur ce point dans la base de connaissances NARSA. "
            "Pour une réponse sûre, consultez khadamatnarsa.ma ou contactez la NARSA."
        ),
        "small_talk": (
            "Bonjour ! Je suis l'assistant NARSA. Posez-moi une question sur le permis de conduire, "
            "la carte grise, la visite technique, les amendes ou les démarches auprès de la NARSA."
        ),
    },
    "ar": {
        "intro": "إليك أقرب المقاطع إلى سؤالك في قاعدة معارف NARSA (وهي مكتوبة بالفرنسية):",
        "footer": (
            "هذه المقاطع منقولة كما هي. قد تتغير المبالغ والآجال، لذا تحقق منها على khadamatnarsa.ma قبل أي إجراء."
        ),
        "not_found": (
            "لم أجد معلومات موثوقة حول هذه النقطة في قاعدة معارف NARSA. "
            "للحصول على جواب مؤكد، يُرجى زيارة khadamatnarsa.ma أو التواصل مع NARSA."
        ),
        "small_talk": (
            "مرحبا! أنا مساعد NARSA. اطرح عليّ سؤالا حول رخصة السياقة أو البطاقة الرمادية "
            "أو الفحص التقني أو المخالفات أو الإجراءات لدى NARSA."
        ),
    },
    "en": {
        "intro": "Here are the passages of the NARSA knowledge base closest to your question (written in French):",
        "footer": (
            "These excerpts are quoted as they are. Fees and deadlines may change: "
            "check them on khadamatnarsa.ma before any procedure."
        ),
        "not_found": (
            "I found no reliable information on this point in the NARSA knowledge base. "
            "For a reliable answer, check khadamatnarsa.ma or contact NARSA."
        ),
        "small_talk": (
            "Hello! I am the NARSA assistant. Ask me about driving licences, vehicle registration, "
            "technical inspection, fines or NARSA procedures."
        ),
    },
}


@dataclass(frozen=True)
class RetrievedPassage:
    passage: Passage
    score: float  # similarité cosinus avec la question


def not_found_message(language: Language) -> str:
    return _MESSAGES[language]["not_found"]


def small_talk_message(language: Language) -> str:
    return _MESSAGES[language]["small_talk"]


def select_cited_passages(passages: Sequence[RetrievedPassage]) -> list[RetrievedPassage]:
    """Passages que la réponse cite : les meilleurs documents, et leurs meilleurs passages.

    Ce sont aussi les sources renvoyées au Backend : le contrat demande les passages
    utilisés pour construire la réponse, pas tous ceux retrouvés.
    """
    by_document: dict[str, list[RetrievedPassage]] = {}
    for item in passages:  # déjà triés du plus au moins pertinent
        by_document.setdefault(item.passage.document_id, []).append(item)
    return [item for items in list(by_document.values())[:MAX_DOCUMENTS] for item in items[:MAX_PASSAGES_PER_DOCUMENT]]


def compose_extractive_answer(cited: Sequence[RetrievedPassage], language: Language) -> str:
    """Réponse en Markdown : documents du plus au moins pertinent, passages dans l'ordre de lecture."""
    by_document: dict[str, list[RetrievedPassage]] = {}
    for item in cited:
        by_document.setdefault(item.passage.document_id, []).append(item)

    lines = [_MESSAGES[language]["intro"], ""]
    for items in by_document.values():
        lines.append(f"**{items[0].passage.document_label}**")
        for item in sorted(items, key=lambda i: i.passage.position):
            lines.append(f"- *{item.passage.section}* : {_one_line(item.passage.text)}")
        lines.append("")
    lines.append(_MESSAGES[language]["footer"])
    return "\n".join(lines)


def _one_line(text: str) -> str:
    """Un passage tient sur une ligne de liste : ses propres éléments sont séparés par « ; »."""
    # « ; » final retiré : un élément de liste qui en porte déjà un donnerait « ; ; »
    parts = [line.strip().removeprefix("- ").strip().rstrip(" ;") for line in text.splitlines()]
    return " ; ".join(part for part in parts if part)
