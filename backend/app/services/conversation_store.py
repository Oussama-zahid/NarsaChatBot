"""Stockage des conversations et des messages EN MÉMOIRE.

Suffisant pour le développement et la démonstration : les données disparaissent au
redémarrage du serveur. L'interface publique (create, list_all, get, get_messages,
append_exchange, set_feedback, delete) permettra de le remplacer par une base de données sans
toucher aux controllers.
"""

import threading
import uuid
from datetime import UTC, datetime

from app.core.exceptions import ConversationNotFoundError, FeedbackNotAllowedError, MessageNotFoundError
from app.schemas.conversation import Conversation, Feedback, Message

TITLE_MAX_LENGTH = 60


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def utc_now() -> datetime:
    return datetime.now(UTC)


def derive_title(text: str) -> str:
    """Titre lisible à partir de la première question (sur une ligne, tronqué)."""
    title = " ".join(text.split())
    return title if len(title) <= TITLE_MAX_LENGTH else title[: TITLE_MAX_LENGTH - 1].rstrip() + "…"


class ConversationStore:
    def __init__(self) -> None:
        self._conversations: dict[str, Conversation] = {}
        self._messages: dict[str, list[Message]] = {}
        # Protège les écritures si le serveur traite plusieurs requêtes en parallèle
        self._lock = threading.Lock()

    def create(self, title: str | None = None, *, conversation_id: str | None = None) -> Conversation:
        now = utc_now()
        conversation = Conversation(id=conversation_id or new_id("conv"), title=title, created_at=now, updated_at=now)
        with self._lock:
            self._conversations[conversation.id] = conversation
            self._messages[conversation.id] = []
        return conversation

    def list_all(self) -> list[Conversation]:
        """Conversations triées de la plus récemment active à la plus ancienne."""
        with self._lock:
            return sorted(self._conversations.values(), key=lambda c: c.updated_at, reverse=True)

    def get(self, conversation_id: str) -> Conversation:
        conversation = self._conversations.get(conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(detail=f"id={conversation_id}")
        return conversation

    def get_messages(self, conversation_id: str) -> list[Message]:
        self.get(conversation_id)  # 404 si inconnue
        with self._lock:
            return list(self._messages[conversation_id])

    def append_exchange(self, conversation_id: str, user_message: Message, assistant_message: Message) -> Conversation:
        """Enregistre une question ET sa réponse ensemble (jamais de question orpheline)."""
        with self._lock:
            conversation = self._conversations.get(conversation_id)
            if conversation is None:
                # Supprimée pendant la génération de la réponse
                raise ConversationNotFoundError(detail=f"id={conversation_id}")
            self._messages[conversation_id].extend([user_message, assistant_message])
            updated = conversation.model_copy(
                update={
                    "updated_at": assistant_message.created_at,
                    "title": conversation.title or derive_title(user_message.content),
                }
            )
            self._conversations[conversation_id] = updated
            return updated

    def set_feedback(self, conversation_id: str, message_id: str, feedback: Feedback) -> Message:
        """Remplace l'avis porté sur une réponse de l'assistant et renvoie le message à jour."""
        self.get(conversation_id)  # 404 si inconnue
        with self._lock:
            messages = self._messages.get(conversation_id, [])
            for index, message in enumerate(messages):
                if message.id != message_id:
                    continue
                if message.role != "assistant":
                    raise FeedbackNotAllowedError(detail=f"message={message_id} role={message.role}")
                updated = message.model_copy(update={"feedback": feedback})
                messages[index] = updated
                return updated
        raise MessageNotFoundError(detail=f"conversation={conversation_id} message={message_id}")

    def delete(self, conversation_id: str) -> None:
        with self._lock:
            if self._conversations.pop(conversation_id, None) is None:
                raise ConversationNotFoundError(detail=f"id={conversation_id}")
            self._messages.pop(conversation_id, None)
