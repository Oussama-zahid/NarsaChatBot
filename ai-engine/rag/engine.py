"""Moteur RAG : une question devient une réponse accompagnée de ses sources.

    salutation (« Bonjour ») → message de présentation, sans recherche
    question → (question précédente si c'est une relance courte) → vecteur
             → passages les plus proches dans l'index → filtrage par score minimal
             → réponse citant les passages retenus, ou message « rien trouvé »

Reconstruire ou vérifier l'index à la main (depuis ai-engine/) :
    python -m rag.engine
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from config import Settings, get_settings
from nlp.chunking import DEFAULT_MAX_WORDS, Passage, chunk_document
from nlp.text import Language, detect_language, is_small_talk
from rag.answer import (
    RetrievedPassage,
    compose_extractive_answer,
    not_found_message,
    select_cited_passages,
    small_talk_message,
)
from rag.embedder import Embedder, create_embedder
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
    def __init__(self, index: VectorIndex, embedder: Embedder, min_score: float):
        self.index = index
        self.embedder = embedder
        self.min_score = min_score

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
        results = self.retrieve(build_search_query(question, previous_questions), top_k)
        best_score = max(results[0].score, 0.0) if results else 0.0
        relevant = [item for item in results if item.score >= self.min_score]
        if not relevant:
            # Contrat d'API : rien de pertinent → message explicite, aucune source, confiance faible
            return EngineAnswer(not_found_message(language), [], language, round(best_score, 2))
        cited = select_cited_passages(relevant)
        return EngineAnswer(compose_extractive_answer(cited, language), cited, language, round(best_score, 2))


def build_search_query(question: str, previous_questions: Sequence[str]) -> str:
    """Complète une relance courte avec la question précédente de l'utilisateur.

    « Et pour une moto ? » ne veut rien dire seul : chercher « Combien coûte la visite
    technique ? Et pour une moto ? » retrouve les bons passages.
    """
    if len(question.split()) > FOLLOW_UP_MAX_WORDS:
        return question
    previous = next((q for q in reversed(previous_questions) if q.strip() and q.strip() != question.strip()), None)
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
    return RagEngine(load_or_build_index(settings, embedder), embedder, settings.rag_min_score)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    engine = create_engine()
    print(f"Index prêt : {len(engine.index)} passages, score minimal {engine.min_score}")
