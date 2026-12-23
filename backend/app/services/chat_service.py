"""Logique métier du chat : traduction entre le format du Frontend et le contrat AI.

Ce service ne fait AUCUN traitement d'IA (pas de RAG, pas de NLP) : il prépare la
requête pour l'AI Engine, l'envoie via AIEngineClient et convertit la réponse.
"""

import time

from app.clients.ai_engine_client import AIEngineClient
from app.core.exceptions import AppError
from app.schemas.ai_engine import AIHistoryItem, AIQueryRequest, AIQueryResponse, AISource
from app.schemas.chat import HistoryItem, ServiceHealth
from app.schemas.conversation import Source


class ChatService:
    def __init__(self, ai_client: AIEngineClient, *, history_max: int) -> None:
        self._ai = ai_client
        self._history_max = history_max

    def build_ai_request(self, question: str, session_id: str, history: list[HistoryItem]) -> AIQueryRequest:
        """Frontend → contrat AI : message → question, conversation_id → session_id."""
        recent = history[-self._history_max :] if self._history_max else []
        return AIQueryRequest(
            question=question,
            session_id=session_id,
            language="auto",
            history=[AIHistoryItem(role=item.role, content=item.content) for item in recent],
        )

    async def ask(
        self, question: str, session_id: str, history: list[HistoryItem], *, request_id: str | None = None
    ) -> AIQueryResponse:
        return await self._ai.query(self.build_ai_request(question, session_id, history), request_id=request_id)

    @staticmethod
    def to_sources(ai_sources: list[AISource]) -> list[Source]:
        """Contrat AI → Frontend : sources[].document devient sources[].title."""
        return [Source(title=s.document, url=s.url, excerpt=s.excerpt, score=s.score) for s in ai_sources]

    async def check_ai_engine(self) -> ServiceHealth:
        """État de l'AI Engine. Ne lève jamais : une panne est un résultat, pas une erreur."""
        started = time.perf_counter()
        try:
            health = await self._ai.health()
        except AppError as exc:
            # exc.message est un texte générique (pas d'URL interne ni de trace)
            return ServiceHealth(status="down", detail=exc.message)

        latency_ms = round((time.perf_counter() - started) * 1000)
        if health.status == "ok" and health.index_loaded is not False:
            return ServiceHealth(status="up", version=health.version, latency_ms=latency_ms)
        detail = "Index de recherche non chargé." if health.index_loaded is False else "Service dégradé."
        return ServiceHealth(status="degraded", version=health.version, detail=detail, latency_ms=latency_ms)
