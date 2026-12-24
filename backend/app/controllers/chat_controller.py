"""Cas d'usage du chat : envoyer un message, vérifier l'état des services.

Le controller orchestre : il retrouve (ou prévoit) la conversation, appelle le
ChatService, enregistre l'échange et assemble la réponse attendue par le Frontend.
Il ne contient ni code HTTP (rôle des routes) ni appel réseau (rôle du client AI).
"""

from sqlalchemy import Engine
from starlette.concurrency import run_in_threadpool

from app.core.config import APP_VERSION
from app.core.metrics import Metrics
from app.db.engine import check_database
from app.schemas.chat import (
    ChatMessageRequest,
    ChatMessageResponse,
    ChatMetadata,
    HealthResponse,
    HealthServices,
    ServiceHealth,
)
from app.schemas.conversation import Message
from app.services.chat_service import ChatService
from app.services.conversation_store import ConversationStore, new_id, utc_now


class ChatController:
    def __init__(
        self, chat_service: ChatService, store: ConversationStore, db_engine: Engine, metrics: Metrics
    ) -> None:
        self._chat = chat_service
        self._store = store
        self._db_engine = db_engine
        self._metrics = metrics

    async def send_message(
        self, user_id: str, request: ChatMessageRequest, *, request_id: str | None = None
    ) -> ChatMessageResponse:
        # Les accès à la base sont bloquants : ils passent par un autre thread, pour que les
        # questions des autres utilisateurs continuent d'avancer pendant ce temps.
        # 1. Conversation : existante (404 si inconnue) ou nouvelle.
        #    Une nouvelle conversation n'est enregistrée qu'APRÈS une réponse réussie,
        #    pour ne pas laisser de conversation vide si l'AI Engine échoue.
        if request.conversation_id:
            conversation_id = request.conversation_id
            await run_in_threadpool(self._store.get, user_id, conversation_id)
            is_new = False
        else:
            conversation_id = new_id("conv")
            is_new = True

        user_message = Message(id=new_id("msg"), role="user", content=request.message, created_at=utc_now())

        # 2. Appel de l'AI Engine (lève une AppError en cas de problème)
        ai_response = await self._chat.ask(request.message, conversation_id, request.history, request_id=request_id)

        # 3. Enregistrement de la question et de la réponse ensemble
        assistant_message = Message(
            id=new_id("msg"),
            role="assistant",
            content=ai_response.answer,
            created_at=utc_now(),
            sources=self._chat.to_sources(ai_response.sources),
            trace=ai_response.trace,
        )
        conversation = await run_in_threadpool(
            self._store.append_exchange,
            user_id,
            conversation_id,
            user_message,
            assistant_message,
            is_new=is_new,
            language=ai_response.language,
            response_ms=ai_response.processing_time_ms,
        )
        self._metrics.count_question(ai_response.trace, ai_response.language)

        return ChatMessageResponse(
            conversation_id=conversation_id,
            message=assistant_message,
            user_message=user_message,
            conversation=conversation,
            metadata=ChatMetadata(
                language=ai_response.language,
                confidence=ai_response.confidence,
                processing_time_ms=ai_response.processing_time_ms,
                request_id=request_id,
            ),
        )

    async def health(self) -> HealthResponse:
        # Si ce code s'exécute, le Backend répond : il est « up » par définition.
        backend = ServiceHealth(status="up", version=APP_VERSION)
        ai_engine = await self._chat.check_ai_engine()
        database = await run_in_threadpool(check_database, self._db_engine)
        overall = "ok" if ai_engine.status == database.status == "up" else "degraded"
        services = HealthServices(backend=backend, ai_engine=ai_engine, database=database)
        return HealthResponse(status=overall, services=services)
