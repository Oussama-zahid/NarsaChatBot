"""Mise en forme de la réponse à partir des passages retrouvés (mode « extractif »).

Sans modèle de langage, l'AI Engine ne rédige pas : il recompose la réponse avec les lignes des
fiches d'où viennent les passages les plus pertinents, telles qu'elles sont écrites (listes,
tableaux, montants en gras) et avec leurs étiquettes de preuve ([Officiel]…). Il ne peut donc
rien inventer. Il ne garde de ces lignes que ce qui traite du sujet de la question
(`relevant_lines`), dans cet ordre :

    fiche la plus proche : sections qui traitent du sujet (la réponse directe) → Résumé
    → autres sections → Exemple → points incertains
    → autres fiches proches → conseil de prévention → lexique → sources → avertissement
Quand une clé Claude est configurée, la réponse rédigée par Claude remplace celle-ci
(voir rag/generator.py).
"""

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass

from nlp.chunking import SUMMARY_SECTION, Passage
from nlp.intent import SUBJECT_THEMES, QueryIntent, detect_themes, themes_in_order
from nlp.text import Language, plain_lines, to_plain_text
from rag.advice import ADVICE_SOURCE
from rag.fiches import EXAMPLE_SECTION, FicheText, is_official
from rag.glossary import Term, find_terms
from rag.ranking import matches_intent

# Au-delà, la réponse devient trop longue pour être lue : la fiche la plus proche est citée
# par ses 2 meilleurs passages, les autres fiches par leur meilleur passage seulement
MAX_DOCUMENTS = 3
MAX_PASSAGES_FIRST_DOCUMENT = 2
MAX_PASSAGES_OTHER_DOCUMENTS = 1
# Une autre fiche n'est citée que si son score est à moins de 0,025 de celui de la première :
# la plus petite valeur qui ne fait perdre aucune bonne fiche sur le jeu de développement
# (voir evaluation/README.md). Plus loin, elle relève souvent d'un autre sujet.
MAX_SCORE_GAP = 0.025
# Sections annexes : affichées après la réponse, et jamais pour une fiche secondaire
LATE_SECTIONS = ("Textes de référence", "Points incertains", "Consigne")
MAX_SOURCE_LINKS = 2

_LIST_ITEM = re.compile(r"(- |\d+\. )")
_LIST_OR_TABLE = re.compile(r"(- |\d+\. |\|)")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
# Ce qui suit les phrases qu'il appuie : étiquette de preuve « **[Officiel]** », ou parenthèse de
# liens « ([Loi 52-05](…) ; [maroctl.com](…)) ». Entre deux liens, les espaces et le « ; » ne se
# lisent que d'une façon, et la recherche ne part que du début des espaces : temps linéaire
_TAIL_LINK = r"\[[^\]]*\]\([^)\s]*\)"
_TAIL = re.compile(rf"(?<!\s)\s*(?:\*\*\[[^\]]+\]\*\*|\(\s*{_TAIL_LINK}(?:\s*(?:;\s*)?{_TAIL_LINK})*\s*(?:;\s*)?\))")
# Fin de phrase : un point suivi d'une majuscule ou d'une lettre arabe (« (art. 7) » ne coupe pas)
_LEADING_PUNCTUATION = re.compile(r"^[.,;:]+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Ý«*\u0600-\u06FF])")

_MESSAGES: dict[Language, dict[str, str]] = {
    "fr": {
        # Annonce avant la réponse : seulement quand les fiches ne sont pas dans la langue de la question
        "lead": "",
        "others": "Autres fiches proches de votre question :",
        "advice": "Conseil de prévention",
        "sources": "Sources",
        "official": "officielle",
        "consulted": "consultées le",
        "colon": " :",
        "glossary": "Lexique",
        "drafted": (
            "Réponse rédigée automatiquement par un modèle de langage local, à partir des fiches citées "
            "ci-dessous. En cas de différence, ce sont les extraits qui font foi."
        ),
        "extracts": "Ce que disent les fiches (extraits exacts) :",
        "footer": (
            "Ces extraits sont cités tels quels. Les montants et les délais peuvent changer : "
            "vérifiez-les sur [khadamatnarsa.ma](https://khadamatnarsa.ma) avant toute démarche."
        ),
        "legend": "Niveau de preuve :",
        "not_found": (
            "Je n'ai trouvé aucune information fiable sur ce point dans la base de connaissances NARSA.\n\n"
            "Vous pouvez :\n"
            "- reformuler votre question en nommant la démarche (permis, carte grise, visite technique, "
            "amende…) ;\n"
            "- consulter [khadamatnarsa.ma](https://khadamatnarsa.ma) ou contacter la NARSA pour une réponse sûre."
        ),
        "small_talk": (
            "Bonjour ! Je suis l'assistant NARSA, l'Agence nationale de la sécurité routière du Maroc. "
            "Je réponds à vos questions sur :\n"
            "- le **permis de conduire** : obtention, renouvellement, duplicata, permis étranger ;\n"
            "- la **carte grise** et l'immatriculation ;\n"
            "- la **visite technique** ;\n"
            "- le **Code de la route** : vitesses, amendes, fourrière ;\n"
            "- les **services de la NARSA** et ses portails en ligne.\n\n"
            "Par exemple : « Combien coûte la visite technique ? »"
        ),
    },
    "ar": {
        "lead": "إليك ما تقوله بطاقات قاعدة معارف NARSA (وهي مكتوبة بالفرنسية):",
        "summary_ar": "الخلاصة بالعربية (ترجمة غير رسمية للبطاقة)",
        "details": "التفاصيل كما وردت في البطاقة:",
        "others": "بطاقات أخرى قريبة من سؤالك:",
        "advice": "نصيحة وقائية",
        "sources": "المصادر",
        "official": "رسمي",
        "consulted": "اطُّلع عليها في",
        "colon": ":",
        "glossary": "مصطلحات",
        "drafted": (
            "صاغ هذا الجواب تلقائيا نموذج لغوي محلي انطلاقا من البطاقات المذكورة أسفله. "
            "في حالة الاختلاف، يُعتمد على المقتطفات."
        ),
        "extracts": "",
        "footer": (
            "هذه المقاطع منقولة كما هي. قد تتغير المبالغ والآجال، لذا تحقق منها على "
            "[khadamatnarsa.ma](https://khadamatnarsa.ma) قبل أي إجراء."
        ),
        "legend": "مستوى الإثبات:",
        "not_found": (
            "لم أجد معلومات موثوقة حول هذه النقطة في قاعدة معارف NARSA.\n\n"
            "يمكنك:\n"
            "- إعادة صياغة سؤالك مع ذكر الإجراء (رخصة السياقة، البطاقة الرمادية، الفحص التقني، المخالفة…)؛\n"
            "- زيارة [khadamatnarsa.ma](https://khadamatnarsa.ma) أو التواصل مع NARSA للحصول على جواب مؤكد."
        ),
        "small_talk": (
            "مرحبا! أنا مساعد NARSA، الوكالة الوطنية للسلامة الطرقية بالمغرب. أجيب عن أسئلتك حول:\n"
            "- **رخصة السياقة**: الحصول عليها، تجديدها، نظيرها، الرخصة الأجنبية؛\n"
            "- **البطاقة الرمادية** والترقيم؛\n"
            "- **الفحص التقني**؛\n"
            "- **مدونة السير**: السرعة، المخالفات، المحجز؛\n"
            "- **خدمات NARSA** ومنصاتها الإلكترونية.\n\n"
            "مثال: «كم ثمن الفحص التقني للسيارة؟»"
        ),
    },
    "en": {
        "lead": "Here is what the NARSA knowledge base says (its entries are written in French):",
        "others": "Other entries close to your question:",
        "advice": "Prevention tip",
        "sources": "Sources",
        "official": "official",
        "consulted": "consulted on",
        "colon": ":",
        "glossary": "Glossary",
        "drafted": (
            "This answer was written automatically by a local language model from the entries quoted "
            "below. If they differ, the excerpts prevail."
        ),
        "extracts": "",
        "footer": (
            "These excerpts are quoted as they are. Fees and deadlines may change: "
            "check them on [khadamatnarsa.ma](https://khadamatnarsa.ma) before any procedure."
        ),
        "legend": "Evidence level:",
        "not_found": (
            "I found no reliable information on this point in the NARSA knowledge base.\n\n"
            "You can:\n"
            "- rephrase your question and name the procedure (driving licence, registration, "
            "technical inspection, fine…);\n"
            "- check [khadamatnarsa.ma](https://khadamatnarsa.ma) or contact NARSA for a reliable answer."
        ),
        "small_talk": (
            "Hello! I am the assistant of NARSA, Morocco's National Road Safety Agency. "
            "I answer questions about:\n"
            "- **driving licences**: obtaining, renewing, replacing, foreign licences;\n"
            "- **vehicle registration** (carte grise);\n"
            "- **technical inspection**;\n"
            "- the **Highway Code**: speed limits, fines, impound;\n"
            "- **NARSA services** and their online portals.\n\n"
            'For example: "How do I pay a speed camera fine?"'
        ),
    },
}

# Sens des étiquettes de preuve des fiches (voir knowledge/README.md), rappelé sous la réponse
_EVIDENCE: dict[Language, dict[str, str]] = {
    "fr": {
        "Officiel": "site de la NARSA, portail de l'État ou texte consolidé",
        "Texte reproduit": "texte officiel lu dans une reproduction privée, montants à vérifier",
        "Secondaire": "presse ou guide privé, à titre indicatif",
        "Annoncé": "projet ou annonce, pas encore une règle en vigueur",
        "Contradictoire": "les sources divergent",
    },
    "ar": {
        "Officiel": "موقع NARSA أو بوابة حكومية أو نص قانوني مُحيَّن",
        "Texte reproduit": "نص رسمي منقول عن موقع خاص، والمبالغ تحتاج إلى تحقق",
        "Secondaire": "صحافة أو دليل خاص، للاستئناس فقط",
        "Annoncé": "مشروع أو إعلان، ليس قاعدة سارية بعد",
        "Contradictoire": "المصادر متضاربة",
    },
    "en": {
        "Officiel": "NARSA website, government portal or consolidated legal text",
        "Texte reproduit": "official text read in a private reproduction, amounts to be checked",
        "Secondaire": "press or private guide, indicative only",
        "Annoncé": "project or announcement, not yet a rule in force",
        "Contradictoire": "sources disagree",
    },
}


@dataclass(frozen=True)
class RetrievedPassage:
    passage: Passage
    score: float  # similarité cosinus avec la question, renvoyée au Backend
    # Pertinence qui sert au classement : la similarité, plus le bonus des thèmes de la question
    # que le passage traite (rag/ranking.py). Par défaut, la similarité seule.
    relevance: float | None = None

    @property
    def ranking_score(self) -> float:
        return self.score if self.relevance is None else self.relevance


def not_found_message(language: Language) -> str:
    return _MESSAGES[language]["not_found"]


def small_talk_message(language: Language) -> str:
    return _MESSAGES[language]["small_talk"]


def fixed_texts() -> list[str]:
    """Textes fixes que la réponse peut contenir (intitulés, avertissement, niveaux de preuve), toutes langues.

    Sert à l'évaluation : tout le reste d'une réponse extractive doit venir des fiches.
    """
    return [text for table in (*_MESSAGES.values(), *_EVIDENCE.values()) for text in table.values()]


def source_labels() -> list[str]:
    """Intitulé de la liste des sources (« Sources »), toutes langues : elle n'est pas le contenu de la réponse."""
    return [messages["sources"] for messages in _MESSAGES.values()]


def select_cited_passages(
    passages: Sequence[RetrievedPassage], overviews: Collection[str] = ()
) -> list[RetrievedPassage]:
    """Passages que la réponse cite ; ce sont aussi les sources renvoyées au Backend.

    La fiche la plus proche est citée par ses 2 meilleurs passages hors sections annexes
    (« Points incertains »…), sauf si elle n'a rien d'autre. Deux autres fiches au plus le
    sont par leur meilleur passage hors sections annexes, si leur score est proche de celui
    de la première (MAX_SCORE_GAP). Un document de vue d'ensemble (`overviews` : présentation
    d'un domaine, registre des contradictions) n'est jamais cité en second : il n'ajouterait
    que du texte général. Le contrat demande les passages utilisés pour construire la réponse,
    pas tous ceux retrouvés.
    """
    by_document: dict[str, list[RetrievedPassage]] = {}
    for item in passages:  # déjà triés du plus au moins pertinent
        by_document.setdefault(item.passage.document_id, []).append(item)
    documents = list(by_document.values())[:MAX_DOCUMENTS]
    if not documents:
        return []
    first, *others = documents
    cited = ([item for item in first if not _is_late(item.passage.section)] or first)[:MAX_PASSAGES_FIRST_DOCUMENT]
    for items in others:
        if items[0].passage.document_id in overviews:
            continue
        useful = [item for item in items if not _is_late(item.passage.section)]
        if useful and first[0].ranking_score - items[0].ranking_score <= MAX_SCORE_GAP:
            cited += useful[:MAX_PASSAGES_OTHER_DOCUMENTS]
    return cited


def compose_extractive_answer(
    cited: Sequence[RetrievedPassage],
    language: Language,
    fiches: Mapping[str, FicheText] | None = None,
    glossary: Sequence[Term] = (),
    intent: QueryIntent | None = None,
    advice: str | None = None,
) -> str:
    """Réponse en Markdown : la fiche la plus proche, puis les autres, un conseil, le lexique et les sources.

    La réponse commence par la section qui traite du sujet de la question (`intent`). Les lignes
    citées sont reprises telles qu'elles sont écrites dans la fiche, une seule fois ; d'une
    liste ou d'un tableau, on ne garde que les éléments qui parlent du sujet, et d'un paragraphe,
    on retire les phrases qui parlent d'un autre sujet. Sans le texte de la fiche (`fiches`),
    les passages cités sont affichés en liste. L'exemple de la fiche la plus proche n'est
    affiché que s'il traite du sujet de la question. `advice` : conseil de prévention du sujet.
    """
    messages = _MESSAGES[language]
    intent = intent or QueryIntent(frozenset())
    by_document: dict[str, list[RetrievedPassage]] = {}
    for item in cited:
        by_document.setdefault(item.passage.document_id, []).append(item)

    blocks: list[str] = [f"*{messages['lead']}*"] if messages["lead"] else []
    first = (fiches or {}).get(cited[0].passage.document_id) if cited else None
    if language == "ar" and first and (summary := arabic_summary(first.summary_ar, intent)):
        # Question en arabe : la réponse directe en arabe d'abord, puis le texte français de la fiche
        blocks += [f"**{messages['summary_ar']}{messages['colon']}** {summary}", f"*{messages['details']}*"]
    sources: list[str] = []
    for rank, items in enumerate(by_document.values()):
        fiche = (fiches or {}).get(items[0].passage.document_id)
        if rank == 1:
            blocks.append(f"*{messages['others']}*")
        if rank > 0:
            blocks.append(f"### {items[0].passage.document_label}")
        with_example = rank == 0 and fiche is not None and _example_fits(fiche.example, intent)
        parts = _document_parts(items, fiche, intent, with_example=with_example)
        blocks += parts
        if fiche and (line := _sources_line(items[0].passage.document_label, fiche, "\n".join(parts), language)):
            sources.append(line)
    if advice:
        label, url = ADVICE_SOURCE
        blocks.append(f"**{messages['advice']}{messages['colon']}** {advice} ([{label}]({url}))")
    if terms := find_terms("\n\n".join(blocks), list(glossary), language):
        lexicon = "\n".join(f"- **{term}**{messages['colon']} {definition}" for term, definition in terms)
        blocks.append(f"**{messages['glossary']}**\n\n{lexicon}")
    if sources:
        blocks.append(f"**{messages['sources']}**\n\n" + "\n".join(sources))
    body = "\n\n".join(blocks)
    return f"{body}\n\n{_footer(body, language)}"


def compose_hybrid_answer(
    drafted: str,
    cited: Sequence[RetrievedPassage],
    language: Language,
    fiches: Mapping[str, FicheText] | None = None,
    intent: QueryIntent | None = None,
) -> str:
    """Réponse rédigée par le modèle local, puis les extraits exacts des fiches qu'il dit avoir utilisées.

    Un petit modèle lit parfois mal un passage (une limite de vitesse, un barème) : les extraits,
    recopiés tels quels, permettent de vérifier. Ni lexique ni conseil, pour rester court ; en
    arabe et en anglais, l'annonce des extraits est celle de la réponse extractive.
    """
    messages = _MESSAGES[language]
    extracts = compose_extractive_answer(cited, language, fiches, (), intent, None)
    heading = f"**{messages['extracts']}**\n\n" if messages["extracts"] else ""
    return f"{drafted.strip()}\n\n*{messages['drafted']}*\n\n---\n\n{heading}{extracts}"


def arabic_summary(summary: str, intent: QueryIntent) -> str:
    """Le Résumé arabe d'une fiche, sans les phrases d'un autre sujet que celui de la question.

    Vide si la fiche n'en a pas, ou si aucune phrase gardée ne parle du sujet demandé : le Résumé
    de R2 (vitesse, alcool, ceinture…) ne répond pas à une question sur un sujet qu'il ne cite pas.
    """
    if not summary:
        return ""
    kept = relevant_lines(summary, intent, summary=True)
    subjects = intent.specific_themes & SUBJECT_THEMES
    return kept if kept and (not subjects or _mentions(to_plain_text(kept), subjects)) else ""


def _document_parts(
    items: Sequence[RetrievedPassage], fiche: FicheText | None, intent: QueryIntent, *, with_example: bool
) -> list[str]:
    """Sections citées d'une fiche : celles qui traitent du sujet, le Résumé, les autres ; Exemple ; annexes."""
    by_section: dict[str, list[RetrievedPassage]] = {}
    for item in items:
        by_section.setdefault(item.passage.section, []).append(item)
    ranked: list[tuple[tuple[int, int, float], str]] = []
    for section, group in by_section.items():
        passages = sorted((item.passage for item in group), key=lambda passage: passage.position)
        cited = _cited_lines(fiche.sections.get(section, "") if fiche else "", passages)
        summary = section == SUMMARY_SECTION
        markdown = relevant_lines(cited, intent, summary=summary) if cited else _passages_as_list(passages)
        on_subject = matches_intent(intent, detect_themes(to_plain_text(markdown)))
        best = max(item.ranking_score for item in group)
        rank = (2 if _is_late(section) else 0 if on_subject else 1, 0 if summary else 1, -best)
        # Le Résumé est la réponse directe de la fiche : il n'a pas besoin d'intitulé
        ranked.append((rank, markdown if summary else _with_label(section, passages[0], markdown)))
    ranked.sort(key=lambda entry: entry[0])
    answer = [rendered for rank, rendered in ranked if rank[0] < 2]
    late = [rendered for rank, rendered in ranked if rank[0] == 2]
    if with_example and fiche and fiche.example:
        answer.append(_with_label(EXAMPLE_SECTION, items[0].passage, fiche.example))
    return answer + late


def _is_late(section: str) -> bool:
    return section.startswith(LATE_SECTIONS)


def _example_fits(example: str, intent: QueryIntent | None) -> bool:
    """L'exemple d'une fiche qui couvre plusieurs règles ne répond pas à une question sur l'une d'elles.

    Il doit traiter du sujet de la question, et d'abord de lui : l'exemple de la vitesse qui finit
    par « il ne tient pas son téléphone en main » ne répond pas à une question sur le téléphone.
    """
    if intent is None:
        return True
    subjects = [theme for theme in themes_in_order(example) if theme in SUBJECT_THEMES]
    if intent.specific_themes & SUBJECT_THEMES and subjects:
        return subjects[0] in intent.specific_themes
    return matches_intent(intent, detect_themes(example))


def relevant_lines(markdown: str, intent: QueryIntent, *, summary: bool = False) -> str:
    """Ce qui, dans les lignes citées d'une section, traite du sujet de la question.

    - liste ou tableau : on garde les éléments qui parlent du sujet (« téléphone tenu en main »
      dans la liste des contraventions de 2e classe) ; si aucun n'en parle, on retire ceux qui
      parlent d'un autre sujet (le barème des excès de vitesse, pour une question sur le
      téléphone). Une ligne qui annonce une liste disparaît avec elle, l'en-tête d'un tableau
      reste devant ses lignes gardées ;
    - Résumé (`summary`), qui résume toute la fiche : on retire les phrases qui parlent seulement
      d'un autre sujet (la phrase sur l'alcool, pour une question sur la vitesse), avec leurs
      étiquettes de preuve. Les autres sections traitent d'un seul sujet : leurs phrases restent.
    Une question sans sujet précis (« Quelle différence entre contravention et délit ? ») garde tout.
    """
    asked = intent.specific_themes
    subjects = asked & SUBJECT_THEMES
    if not subjects:
        return markdown
    filtered, items, matched = _filter_items(markdown, lambda plain: _mentions(plain, subjects))
    if items:
        markdown = filtered if matched else _filter_items(markdown, lambda plain: not _other_subject(plain, asked))[0]
    return _filter_sentences(markdown, asked) if summary else markdown


@dataclass
class _Unit:
    kind: str  # "text", "item" (élément de liste et ses sous-éléments), "row" ou "header" (tableau)
    lines: list[str]
    plain: str


def _units(block: str) -> list[_Unit]:
    units: list[_Unit] = []
    for line, plain in plain_lines(block):
        stripped = line.lstrip()
        nested = len(line) > len(stripped) and bool(units) and units[-1].kind == "item"
        if stripped.startswith("|"):
            units.append(_Unit("row" if plain else "header", [line], plain))
        elif nested:  # sous-élément ou suite d'un élément de liste
            units[-1].lines.append(line)
            units[-1].plain += f" {plain}"
        else:
            units.append(_Unit("item" if _LIST_ITEM.match(stripped) else "text", [line], plain))
    return units


def _filter_items(markdown: str, wanted: Callable[[str], bool]) -> tuple[str, int, int]:
    """(Markdown avec les seuls éléments de liste et de tableau `wanted`, nombre d'éléments, nombre gardés)."""
    blocks, items, matched = [], 0, 0
    for block in markdown.split("\n\n"):
        units = _units(block)
        keep = [unit.kind == "text" or wanted(unit.plain) for unit in units]
        for position, unit in enumerate(units):
            if unit.kind in ("item", "row"):
                items += 1
                matched += keep[position]
            elif unit.kind == "header":
                # En-tête d'un tableau : gardé si l'une de ses lignes l'est
                following = [k for u, k in zip(units[position:], keep[position:], strict=True) if u.kind == "row"]
                keep[position] = any(following)
            elif unit.plain.endswith(":") and position + 1 < len(units) and units[position + 1].kind == "item":
                # Ligne qui annonce une liste : gardée si l'un de ses éléments l'est
                end = next((i for i in range(position + 1, len(units)) if units[i].kind != "item"), len(units))
                keep[position] = any(keep[position + 1 : end])
        kept = [line for unit, k in zip(units, keep, strict=True) if k for line in unit.lines]
        if kept:
            blocks.append("\n".join(kept))
    return "\n\n".join(blocks), items, matched


def _filter_sentences(markdown: str, asked: frozenset[str]) -> str:
    """Retire des paragraphes les phrases qui parlent d'un autre sujet que ceux de la question."""
    blocks = []
    for block in markdown.split("\n\n"):
        lines = []
        for unit in _units(block):
            if unit.kind != "text" or unit.plain.endswith(":"):
                lines += unit.lines
            elif kept := _kept_sentences(unit.lines[0], asked):
                lines.append(kept)
        if lines:
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _kept_sentences(line: str, asked: frozenset[str]) -> str:
    """La ligne sans ses phrases hors sujet ; une étiquette de preuve ou un lien suit les phrases qu'il appuie."""
    kept, removed = [], False
    for sentences, tail in _claims(line):
        relevant = [sentence for sentence in sentences if not _other_subject(sentence, asked)]
        removed = removed or len(relevant) < len(sentences)
        if relevant:
            kept.append(" ".join(relevant) + tail)
        elif not sentences:
            kept.append(tail.strip())  # ligne faite d'une étiquette seule : « **[Officiel]** »
    return " ".join(kept).strip() if removed else line


def _claims(line: str) -> list[tuple[list[str], str]]:
    """Phrases de la ligne, groupées avec les étiquettes de preuve et les liens qui les suivent."""
    claims: list[tuple[list[str], str]] = []
    sentences: list[str] = []
    tail = ""
    position = 0
    for match in [*_TAIL.finditer(line), None]:
        chunk = line[position : match.start() if match else len(line)]
        if lead := _LEADING_PUNCTUATION.match(chunk):
            # « **[Officiel]**. La suite » : le point appartient à l'étiquette qui le précède
            tail += lead.group(0)
            chunk = chunk[lead.end() :]
        if chunk.strip():
            if tail:
                claims.append((sentences, tail))
                sentences, tail = [], ""
            sentences += _SENTENCE_END.split(chunk.strip())
        if match:
            tail += match.group(0)
            position = match.end()
    claims.append((sentences, tail))
    return [(sentences, tail) for sentences, tail in claims if sentences or tail]


def _other_subject(text: str, asked: frozenset[str]) -> bool:
    """Vrai si le texte parle d'un sujet précis, mais d'aucun de ceux de la question.

    Une question sans sujet précis (« Quelle différence entre contravention et délit ? ») n'écarte rien.
    """
    asked_subjects = asked & SUBJECT_THEMES
    themes = set(detect_themes(to_plain_text(text)))
    return bool(asked_subjects) and bool(themes & SUBJECT_THEMES) and not themes & asked_subjects


def _mentions(plain: str, themes: frozenset[str]) -> bool:
    return bool(set(detect_themes(plain)) & themes)


def _sources_line(label: str, fiche: FicheText, shown: str, language: Language) -> str:
    """« - Fiche R2 — … (consultées le …) : liens » : d'abord les sources des lignes affichées.

    Une source n'est citée que si elle appuie ce que la réponse affiche : les liens présents dans
    les lignes reprises de la fiche, complétés par ses sources officielles, puis par les autres.
    Les sources officielles sont signalées comme telles.
    """
    messages = _MESSAGES[language]
    links = dict(_LINK.findall(shown)[::-1])  # libellé → adresse, le premier lien affiché l'emporte
    by_url = {url: text for text, url in links.items()}
    for text, url in (*fiche.official_sources, *fiche.other_sources):
        by_url.setdefault(url, text)
    if not by_url:
        return ""
    listed = " · ".join(
        f"[{text}]({url})" + (f" ({messages['official']})" if is_official(url) else "")
        for url, text in list(by_url.items())[:MAX_SOURCE_LINKS]
    )
    when = f" ({messages['consulted']} {_date(fiche.consulted)})" if fiche.consulted else ""
    return f"- {label}{when}{messages['colon']} {listed}"


def _date(iso: str) -> str:
    """« 2026-12-17 » → « 17/12/2026 »."""
    parts = iso.split("-")
    return "/".join(reversed(parts)) if len(parts) == 3 else iso


def _with_label(section: str, passage: Passage, markdown: str) -> str:
    """« **Frais.** 400 DH… », comme dans la fiche ; pas d'intitulé s'il répète le titre."""
    if section in (passage.titre, passage.document_label):
        return markdown
    label = section if section.endswith((".", "?", "!", ":")) or markdown.startswith("(") else f"{section}."
    # Une liste ou un tableau n'est reconnu que s'il commence sur sa propre ligne
    separator = "\n\n" if _LIST_OR_TABLE.match(markdown.lstrip()) else " "
    return f"**{label}**{separator}{markdown}"


def _cited_lines(markdown: str, passages: Sequence[Passage]) -> str:
    """Lignes de la section d'où viennent les passages, avec l'en-tête des tableaux concernés.

    Un passage est fait de phrases et d'éléments de liste ou de tableau, en texte brut : une
    ligne de la fiche est citée si l'un d'eux en fait partie. Une ligne citée qui annonce une
    liste (« plafonné (art. 100) : ») est suivie de toute cette liste, même si le passage
    s'arrête avant : une liste coupée laisserait croire qu'elle est complète.
    """
    units = [unit for passage in passages for unit in passage.text.splitlines() if unit.strip()]
    blocks = []
    for block in markdown.split("\n\n"):
        kept: list[str] = []
        table_header: list[str] = []
        # Retrait de la ligne qui annonce la liste en cours (-1 : un paragraphe), sinon None
        intro: int | None = None
        for line, plain in plain_lines(block):
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if intro is not None and not (_LIST_ITEM.match(stripped) and indent > intro):
                intro = None  # fin de la liste annoncée
            if not plain:
                # En-tête et séparateur d'un tableau : repris devant sa première ligne citée
                table_header += [line] if stripped.startswith("|") else []
            elif intro is not None or any(unit in plain for unit in units):
                if table_header and stripped.startswith("|"):
                    kept += table_header
                    table_header = []
                kept.append(line)
                if intro is None and plain.endswith(":"):
                    intro = indent if _LIST_ITEM.match(stripped) else -1
        if kept:
            blocks.append("\n".join(kept))
    return "\n\n".join(blocks)


def _passages_as_list(passages: Sequence[Passage]) -> str:
    """Passages en texte brut : chaque ligne devient un élément de liste, sans doublon."""
    seen: set[str] = set()
    items: list[str] = []
    for passage in passages:
        for line in passage.text.splitlines():
            line = line.strip()
            if line and line not in seen:
                seen.add(line)
                items.append(line if _LIST_ITEM.match(line) else f"- {line}")
    return "\n".join(items)


def _footer(body: str, language: Language) -> str:
    """Avertissement, puis le sens des étiquettes de preuve présentes dans la réponse."""
    messages = _MESSAGES[language]
    legend = [f"**[{tag}]** {meaning}" for tag, meaning in _EVIDENCE[language].items() if f"[{tag}]" in body]
    footer = f"> {messages['footer']}"
    if legend:
        footer += f"\n>\n> {messages['legend']} " + " · ".join(legend)
    return footer
