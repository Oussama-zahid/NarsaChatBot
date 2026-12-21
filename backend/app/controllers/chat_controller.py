"""Cas d'usage du chat : envoyer un message, vérifier l'état des services.

Le controller orchestre : il retrouve (ou prévoit) la conversation, appelle le
ChatService, enregistre l'échange et assemble la réponse attendue par le Frontend.
Il ne contient ni code HTTP (rôle des routes) ni appel réseau (rôle du client AI).
"""

from app.core.config import APP_VERSION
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
    def __init__(self, chat_service: ChatService, store: ConversationStore) -> None:
        self._chat = chat_service
        self._store = store

    async def send_message(self, request: ChatMessageRequest, *, request_id: str | None = None) -> ChatMessageResponse:
        # 1. Conversation : existante (404 si inconnue) ou nouvelle.
        #    Une nouvelle conversation n'est enregistrée qu'APRÈS une réponse réussie,
        #    pour ne pas laisser de conversation vide si l'AI Engine échoue.
        if request.conversation_id:
            conversation_id = self._store.get(request.conversation_id).id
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
        if is_new:
            self._store.create(conversation_id=conversation_id)
        conversation = self._store.append_exchange(conversation_id, user_message, assistant_message)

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
        overall = "ok" if ai_engine.status == "up" else "degraded"
        return HealthResponse(status=overall, services=HealthServices(backend=backend, ai_engine=ai_engine))
