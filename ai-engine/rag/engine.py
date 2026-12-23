"""Moteur RAG : une question devient une réponse accompagnée de ses sources.

    salutation (« Bonjour ») → message de présentation, sans recherche
    question → (question précédente si c'est une relance courte)
             → réécriture : darija traduite, fautes de frappe corrigées (nlp/rewrite.py)
             → sujets de la question (nlp/intent.py) et vecteur
             → passages classés par similarité, puis par sujet (rag/ranking.py)
             → filtrage par score minimal
             → ni mot du domaine ni sujet propre à la route : hors sujet, « rien trouvé »
             → contrôle de pertinence : la question a un sujet précis (« téléphone », « accident »)
               et aucun passage n'en traite : « rien trouvé » ; sinon les passages qui parlent
               d'autre chose sont écartés
             → passages cités, plus le Résumé de la fiche la plus proche s'il traite du sujet
             → réponse rédigée par Claude à partir de ces passages (si une clé est
               configurée), sinon recomposée avec les lignes des fiches qui traitent du sujet,
               un exemple et un conseil de prévention (rag/answer.py) ; ou « rien trouvé »

Chaque réponse est accompagnée de sa trace (`AnswerTrace`) : la question réellement cherchée,
ses sujets, la durée mesurée de chaque étape exécutée et les passages retenus.

Reconstruire ou vérifier l'index à la main (depuis ai-engine/) :
    python -m rag.engine
"""

import logging
import time
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from config import Settings, get_settings
from nlp.chunking import DEFAULT_MAX_WORDS, Passage, chunk_document
from nlp.intent import QueryIntent, analyze_question
from nlp.rewrite import QueryRewriter
from nlp.text import Language, detect_language, is_in_domain, is_purchase_advice, is_small_talk
from rag.advice import Advice, find_advice, load_advice
from rag.answer import (
    SUMMARY_SECTION,
    RetrievedPassage,
    compose_extractive_answer,
    compose_hybrid_answer,
    not_found_message,
    select_cited_passages,
    small_talk_message,
)
from rag.embedder import Embedder, create_embedder
from rag.fiches import FicheText, build_fiche_texts
from rag.generator import AnswerGenerator, GeneratedAnswer, create_generator
from rag.glossary import Term, load_glossary
from rag.index import VectorIndex, compute_fingerprint
from rag.knowledge import Document, load_documents
from rag.ranking import matches_intent, relevance_scores

logger = logging.getLogger(__name__)

# Une question d'au plus 6 mots (« Et pour une moto ? ») est traitée comme une relance
FOLLOW_UP_MAX_WORDS = 6
# Lexique des sigles et termes juridiques, et conseils de prévention, dans le dossier de la base
GLOSSARY_FILE = "glossaire.yml"
ADVICE_FILE = "conseils.yml"

Outcome = Literal["small_talk", "answered", "not_found", "off_topic"]
StepName = Literal["analysis", "embedding", "retrieval", "validation", "selection", "generation"]


@dataclass(frozen=True)
class TraceStep:
    name: StepName
    duration_ms: float


@dataclass(frozen=True)
class TracedPassage:
    document_id: str
    document_label: str
    section: str
    score: float  # similarité cosinus
    cited: bool  # utilisé pour la réponse


@dataclass
class AnswerTrace:
    """Ce que le moteur a réellement fait pour une question : rien n'y est estimé ni simulé."""

    search_query: str = ""  # texte réellement cherché (relance complétée, darija traduite, fautes corrigées)
    rewritten: bool = False  # la réécriture a modifié la question
    themes: tuple[str, ...] = ()
    outcome: Outcome = "answered"
    answer_mode: Literal["extractive", "generative"] = "extractive"
    model: str | None = None  # modèle qui a rédigé la réponse (mode génératif)
    steps: list[TraceStep] = field(default_factory=list)
    retrieved: int = 0  # passages retrouvés (top_k)
    above_threshold: int = 0  # dont score ≥ RAG_MIN_SCORE
    on_topic: int = 0  # dont qui traitent du sujet de la question
    passages: list[TracedPassage] = field(default_factory=list)

    @property
    def total_ms(self) -> float:
        return sum(step.duration_ms for step in self.steps)


class _Timer:
    """Ajoute à la trace la durée réelle de chaque étape, mesurée avec perf_counter."""

    def __init__(self, trace: AnswerTrace):
        self.trace = trace
        self.started = time.perf_counter()

    def step(self, name: StepName) -> None:
        now = time.perf_counter()
        self.trace.steps.append(TraceStep(name, round((now - self.started) * 1000, 2)))
        self.started = now


@dataclass(frozen=True)
class EngineAnswer:
    answer: str
    sources: list[RetrievedPassage]
    language: Language
    # Score du meilleur passage (similarité cosinus) : un indice, pas une probabilité.
    # None pour une salutation : aucune recherche n'a été faite.
    confidence: float | None
    # Métadonnées (durées mesurées) : deux réponses identiques peuvent avoir des traces différentes
    trace: AnswerTrace = field(default_factory=AnswerTrace, compare=False)


class RagEngine:
    def __init__(
        self,
        index: VectorIndex,
        embedder: Embedder,
        min_score: float,
        generator: AnswerGenerator | None = None,
        *,
        domain_filter: bool = True,
        fiches: Mapping[str, FicheText] | None = None,
        glossary: Sequence[Term] = (),
        advice: Sequence[Advice] = (),
        overviews: Collection[str] = (),
    ):
        self.index = index
        self.embedder = embedder
        self.min_score = min_score
        self.generator = generator
        self.domain_filter = domain_filter
        # Texte des fiches et lexique : la réponse extractive les affiche avec leur mise en forme
        self.fiches = fiches or {}
        self.glossary = glossary
        self.advice = list(advice)
        # Présentations des domaines et registre des contradictions : jamais cités en second
        self.overviews = frozenset(overviews)
        # Vocabulaire de la base : cible de la correction des fautes de frappe
        self.rewriter = QueryRewriter.from_texts(passage.text for passage in index.passages)
        # Rang dans l'index du premier passage du Résumé de chaque fiche
        self._summaries: dict[str, int] = {}
        # Passages en français de chaque fiche (sans le jumeau arabe du Résumé)
        self._rows_by_document: dict[str, list[int]] = {}
        for row, passage in enumerate(index.passages):
            if passage.translated_summary:
                continue
            self._rows_by_document.setdefault(passage.document_id, []).append(row)
            if passage.section == SUMMARY_SECTION:
                self._summaries.setdefault(passage.document_id, row)

    @property
    def answer_mode(self) -> Literal["extractive", "generative"]:
        return "generative" if self.generator is not None else "extractive"

    def retrieve(self, query: str, top_k: int) -> list[RetrievedPassage]:
        """Les `top_k` passages les plus pertinents pour `query`, réécrite comme dans `answer`."""
        query = self.rewriter.rewrite(query)
        return self._search(self.embedder.embed_query(query), analyze_question(query), top_k)

    def _search(self, query_vector: np.ndarray, intent: QueryIntent, top_k: int) -> list[RetrievedPassage]:
        """Les `top_k` passages les plus pertinents : similarité, puis sujet de la question."""
        similarities = self.index.similarities(query_vector)
        relevance = relevance_scores(similarities, intent, [passage.themes for passage in self.index.passages])
        found: dict[int, RetrievedPassage] = {}
        for row in np.argsort(-relevance, kind="stable")[:top_k]:
            # Le jumeau arabe du Résumé désigne la fiche ; on cite le passage en français qui répond
            target = (
                self._twin_target(int(row), relevance, intent) if self.index.passages[row].translated_summary else row
            )
            item = RetrievedPassage(
                self.index.passages[target],
                float(max(similarities[row], similarities[target])),
                float(max(relevance[row], relevance[target])),
            )
            if target not in found or item.ranking_score > found[target].ranking_score:
                found[target] = item
        return sorted(found.values(), key=lambda item: item.ranking_score, reverse=True)

    def _twin_target(self, row: int, relevance: np.ndarray, intent: QueryIntent) -> int:
        """Passage en français à citer quand le jumeau arabe d'un Résumé est trouvé.

        La section de la fiche qui traite du sujet de la question (« Ceinture » de R2 pour
        « حزام السلامة »), la plus pertinente ; sans sujet précis, ou si aucune section n'en
        traite, le Résumé lui-même. Le passage garde le score du jumeau, qui a trouvé la fiche.
        """
        document_id = self.index.passages[row].document_id
        rows = self._rows_by_document.get(document_id, [])
        on_subject = [r for r in rows if matches_intent(intent, self.index.passages[r].themes)]
        if intent.required_themes and on_subject:
            return max(on_subject, key=lambda r: relevance[r])
        return self._summaries.get(document_id, row)

    def _with_summary(
        self, cited: list[RetrievedPassage], query_vector: np.ndarray, intent: QueryIntent
    ) -> list[RetrievedPassage]:
        """Ajoute le Résumé de la fiche la plus proche s'il n'est pas déjà cité et s'il traite du sujet.

        Le Résumé est la réponse directe que la fiche propose : il passe avant les détails et
        les références juridiques. Mais le Résumé d'une fiche qui couvre plusieurs règles
        (vitesse, alcool, téléphone…) ne répond pas à une question sur l'une d'elles : il n'est
        ajouté que s'il traite d'un thème de la question. Son score est sa vraie similarité.
        """
        first = cited[0].passage.document_id
        row = self._summaries.get(first)
        if row is None or any(i.passage.document_id == first and i.passage.section == SUMMARY_SECTION for i in cited):
            return cited
        passage = self.index.passages[row]
        # La fiche a été retenue pour son sujet : son Résumé peut répondre par l'aspect demandé
        # (le barème des sanctions de la fiche R3 pour une question sur le téléphone)
        if not matches_intent(intent, passage.themes, aspect_suffices=True):
            return cited
        similarity = float(self.index.similarities(query_vector)[row])
        summary = RetrievedPassage(
            passage, similarity, float(relevance_scores(np.array([similarity]), intent, [passage.themes])[0])
        )
        return sorted([*cited, summary], key=lambda item: item.ranking_score, reverse=True)

    def answer(
        self,
        question: str,
        *,
        previous_questions: Sequence[str] = (),
        language: Language | None = None,
        top_k: int = 5,
    ) -> EngineAnswer:
        # Mode réellement employé : « generative » seulement si une réponse rédigée est donnée
        trace = AnswerTrace(answer_mode="extractive")
        timer = _Timer(trace)
        language = language or detect_language(question)
        if is_small_talk(question):
            # « Bonjour », « Merci » : rien à chercher, on rappelle ce que l'assistant sait faire
            trace.outcome = "small_talk"
            timer.step("analysis")
            return EngineAnswer(small_talk_message(language), [], language, None, trace)
        previous = find_follow_up_context(question, previous_questions)
        original = build_search_query(question, previous_questions)
        query = self.rewriter.rewrite(original)
        intent = analyze_question(query)
        trace.search_query, trace.rewritten, trace.themes = query, query != original, tuple(sorted(intent.themes))
        timer.step("analysis")
        query_vector = self.embedder.embed_query(query)
        timer.step("embedding")
        results = self._search(query_vector, intent, top_k)
        timer.step("retrieval")
        confidence = round(max(max(item.score for item in results), 0.0), 2) if results else 0.0
        relevant = [item for item in results if item.score >= self.min_score]
        # Une relance (« Et si je l'ai perdu ? ») hérite du vocabulaire de la question précédente ;
        # « Que signifie un feu rouge ? » n'a aucun mot du vocabulaire, mais un sujet propre à la route
        # Un conseil d'achat (« Quel siège auto choisir ? ») n'est pas une démarche, même sur la route
        in_domain = is_in_domain(query) or intent.is_road_question
        off_topic = self.domain_filter and (not in_domain or is_purchase_advice(query))
        # Contrôle de pertinence : un passage proche du domaine mais qui parle d'autre chose ne
        # répond pas. Si la question a un sujet précis et qu'aucun passage n'en traite, la base
        # ne contient pas la réponse.
        on_topic = [item for item in relevant if matches_intent(intent, item.passage.themes)]
        trace.retrieved, trace.above_threshold, trace.on_topic = len(results), len(relevant), len(on_topic)
        timer.step("validation")
        if not on_topic or off_topic:
            # Contrat d'API : rien de pertinent → message explicite, aucune source, confiance du
            # meilleur passage. Claude n'est pas appelé : il n'aurait rien sur quoi s'appuyer.
            trace.outcome = "off_topic" if off_topic else "not_found"
            trace.passages = _traced(results, [])
            return EngineAnswer(not_found_message(language), [], language, confidence, trace)
        cited = self._with_summary(select_cited_passages(on_topic, self.overviews), query_vector, intent)
        timer.step("selection")
        answer = self._compose(question, previous, cited, intent, language, confidence, trace)
        timer.step("generation")
        trace.outcome = "answered" if answer.sources else "not_found"
        trace.passages = _traced(results, answer.sources)
        return EngineAnswer(answer.answer, answer.sources, language, confidence, trace)

    def _compose(
        self,
        question: str,
        previous: str | None,
        cited: list[RetrievedPassage],
        intent: QueryIntent,
        language: Language,
        confidence: float,
        trace: AnswerTrace,
    ) -> EngineAnswer:
        """Réponse rédigée par le modèle si elle est obtenue, sinon passages cités (mode extractif)."""
        if self.generator is not None:
            generated = self.generator.generate(question, cited, language, previous)
            if generated is not None:
                trace.answer_mode, trace.model = "generative", getattr(self.generator, "model", None)
                answer = answer_from_generation(generated, cited, language, confidence)
                if answer.sources and getattr(self.generator, "cites_extracts", False):
                    # Modèle local : sa réponse, puis les extraits exacts des fiches qu'il a utilisées
                    text = compose_hybrid_answer(answer.answer, answer.sources, language, self.fiches, intent)
                    answer = EngineAnswer(text, answer.sources, language, confidence)
                return answer
        tip = find_advice(intent.specific_themes, self.advice)
        text = compose_extractive_answer(
            cited, language, self.fiches, self.glossary, intent, tip.text(language) if tip else None
        )
        return EngineAnswer(text, cited, language, confidence)


def _traced(results: Sequence[RetrievedPassage], sources: Sequence[RetrievedPassage]) -> list[TracedPassage]:
    """Passages retrouvés pour la trace, et ceux qui ont servi à la réponse (le Résumé ajouté compris)."""
    cited = {item.passage.id for item in sources}
    retrieved = {item.passage.id for item in results}
    listed = [*results, *(item for item in sources if item.passage.id not in retrieved)]
    return [
        TracedPassage(
            item.passage.document_id,
            item.passage.document_label,
            item.passage.section,
            round(item.score, 3),
            item.passage.id in cited,
        )
        for item in listed
    ]


def answer_from_generation(
    generated: GeneratedAnswer, cited: Sequence[RetrievedPassage], language: Language, confidence: float
) -> EngineAnswer:
    """Réponse rédigée par Claude ; ses sources sont les passages des fiches qu'il dit avoir utilisées."""
    if not generated.answered or not generated.answer.strip():
        # Les passages ne répondent pas à la question : même réponse que « rien trouvé »
        return EngineAnswer(not_found_message(language), [], language, confidence)
    used = set(generated.used_documents)
    # Identifiants absents ou inconnus : on garde tous les passages transmis plutôt qu'aucune source
    sources = [item for item in cited if item.passage.document_id in used] or list(cited)
    return EngineAnswer(generated.answer.strip(), sources, language, confidence)


def find_follow_up_context(question: str, previous_questions: Sequence[str]) -> str | None:
    """Question précédente de l'utilisateur si `question` est une relance courte, sinon None.

    « Et pour une moto ? » ne veut rien dire seul : chercher « Combien coûte la visite
    technique ? Et pour une moto ? » retrouve les bons passages.
    """
    if len(question.split()) > FOLLOW_UP_MAX_WORDS:
        return None
    return next((q for q in reversed(previous_questions) if q.strip() and q.strip() != question.strip()), None)


def build_search_query(question: str, previous_questions: Sequence[str]) -> str:
    """Texte réellement cherché : la question, précédée de la question précédente si c'est une relance."""
    previous = find_follow_up_context(question, previous_questions)
    return f"{previous} {question}" if previous else question


def build_passages(documents: Sequence[Document], max_words: int = DEFAULT_MAX_WORDS) -> list[Passage]:
    passages: list[Passage] = []
    for document in documents:
        default_url = document.sources[0] if document.sources else None
        translated = " / ".join(title for title in (document.titre_ar, document.titre_en) if title)
        passages.extend(
            chunk_document(
                document.id,
                document.label,
                document.titre,
                document.body,
                default_url,
                max_words,
                translated_titles=translated,
                translated_summary=document.resume_ar,
            )
        )
    return passages


def load_or_build_index(
    settings: Settings, embedder: Embedder, documents: Sequence[Document] | None = None
) -> VectorIndex:
    """Recharge l'index enregistré s'il est à jour, sinon le reconstruit et l'enregistre."""
    if documents is None:
        documents = load_documents(settings.knowledge_dir)
    fingerprint = compute_fingerprint(documents, embedder.id, DEFAULT_MAX_WORDS)
    index = VectorIndex.load(settings.embeddings_dir, fingerprint)
    if index is not None:
        logger.info("Index chargé : %d passages (%d documents)", len(index), len(documents))
        return index
    passages = build_passages(documents)
    logger.info("Construction de l'index : %d passages (%d documents)…", len(passages), len(documents))
    index = VectorIndex(passages, embedder.embed_passages([p.embedding_text() for p in passages]), fingerprint)
    index.save(settings.embeddings_dir)
    return index


def create_engine(settings: Settings | None = None, embedder: Embedder | None = None) -> RagEngine:
    settings = settings or get_settings()
    embedder = embedder or create_embedder(settings)
    documents = load_documents(settings.knowledge_dir)
    index = load_or_build_index(settings, embedder, documents)
    return RagEngine(
        index,
        embedder,
        settings.rag_min_score,
        create_generator(settings),
        domain_filter=settings.rag_domain_filter,
        fiches=build_fiche_texts(documents),
        glossary=load_glossary(settings.knowledge_dir / GLOSSARY_FILE),
        advice=load_advice(settings.knowledge_dir / ADVICE_FILE),
        overviews={document.id for document in documents if document.type != "fiche"},
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    engine = create_engine()
    print(f"Index prêt : {len(engine.index)} passages, score minimal {engine.min_score}, mode {engine.answer_mode}")
