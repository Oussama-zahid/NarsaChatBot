"""Moteur RAG : une question devient une réponse accompagnée de ses sources.

    salutation (« Bonjour ») → message de présentation, sans recherche
    question → (question précédente si c'est une relance courte) → vecteur
             → passages les plus proches dans l'index → filtrage par score minimal
             → aucun mot du domaine dans la question : hors sujet, « rien trouvé »
             → réponse rédigée par Claude à partir des passages retenus (si une clé est
               configurée), sinon passages cités tels quels ; ou message « rien trouvé »

Reconstruire ou vérifier l'index à la main (depuis ai-engine/) :
    python -m rag.engine
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from config import Settings, get_settings
from nlp.chunking import DEFAULT_MAX_WORDS, Passage, chunk_document
from nlp.text import Language, detect_language, is_in_domain, is_small_talk
from rag.answer import (
    RetrievedPassage,
    compose_extractive_answer,
    not_found_message,
    select_cited_passages,
    small_talk_message,
)
from rag.embedder import Embedder, create_embedder
from rag.generator import AnswerGenerator, GeneratedAnswer, create_generator
from rag.index import VectorIndex, compute_fingerprint
from rag.knowledge import Document, load_documents

logger = logging.getLogger(__name__)

# Une question d'au plus 6 mots (« Et pour une moto ? ») est traitée comme une relance
FOLLOW_UP_MAX_WORDS = 6


@dataclass(frozen=True)
class EngineAnswer:
    answer: str
    sources: list[RetrievedPassage]
    language: Language
    # Score du meilleur passage (similarité cosinus) : un indice, pas une probabilité.
    # None pour une salutation : aucune recherche n'a été faite.
    confidence: float | None


class RagEngine:
    def __init__(
        self,
        index: VectorIndex,
        embedder: Embedder,
        min_score: float,
        generator: AnswerGenerator | None = None,
        *,
        domain_filter: bool = True,
    ):
        self.index = index
        self.embedder = embedder
        self.min_score = min_score
        self.generator = generator
        self.domain_filter = domain_filter

    @property
    def answer_mode(self) -> Literal["extractive", "generative"]:
        return "generative" if self.generator is not None else "extractive"

    def retrieve(self, query: str, top_k: int) -> list[RetrievedPassage]:
        query_vector = self.embedder.embed_query(query)
        return [RetrievedPassage(passage, score) for passage, score in self.index.search(query_vector, top_k)]

    def answer(
        self,
        question: str,
        *,
        previous_questions: Sequence[str] = (),
        language: Language | None = None,
        top_k: int = 5,
    ) -> EngineAnswer:
        language = language or detect_language(question)
        if is_small_talk(question):
            # « Bonjour », « Merci » : rien à chercher, on rappelle ce que l'assistant sait faire
            return EngineAnswer(small_talk_message(language), [], language, None)
        previous = find_follow_up_context(question, previous_questions)
        query = build_search_query(question, previous_questions)
        results = self.retrieve(query, top_k)
        confidence = round(max(results[0].score, 0.0), 2) if results else 0.0
        relevant = [item for item in results if item.score >= self.min_score]
        # Une relance (« Et si je l'ai perdu ? ») hérite du vocabulaire de la question précédente
        off_topic = self.domain_filter and not is_in_domain(query)
        if not relevant or off_topic:
            # Contrat d'API : rien de pertinent → message explicite, aucune source, confiance du
            # meilleur passage. Claude n'est pas appelé : il n'aurait rien sur quoi s'appuyer.
            return EngineAnswer(not_found_message(language), [], language, confidence)
        cited = select_cited_passages(relevant)
        if self.generator is not None:
            generated = self.generator.generate(question, cited, language, previous)
            if generated is not None:
                return answer_from_generation(generated, cited, language, confidence)
        return EngineAnswer(compose_extractive_answer(cited, language), cited, language, confidence)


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
            )
        )
    return passages


def load_or_build_index(settings: Settings, embedder: Embedder) -> VectorIndex:
    """Recharge l'index enregistré s'il est à jour, sinon le reconstruit et l'enregistre."""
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
    index = load_or_build_index(settings, embedder)
    return RagEngine(
        index,
        embedder,
        settings.rag_min_score,
        create_generator(settings),
        domain_filter=settings.rag_domain_filter,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    engine = create_engine()
    print(f"Index prêt : {len(engine.index)} passages, score minimal {engine.min_score}, mode {engine.answer_mode}")
