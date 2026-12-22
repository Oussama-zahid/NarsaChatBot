"""Cas d'usage des conversations (historique affiché dans la barre latérale du Frontend)
et des avis portés sur les réponses (👍 / 👎, signalement d'une réponse incorrecte)."""

import json
import logging

from app.schemas.conversation import (
    Conversation,
    ConversationCreate,
    ConversationList,
    Feedback,
    Message,
    MessageList,
)
from app.services.conversation_store import ConversationStore

logger = logging.getLogger(__name__)

LOGGED_COMMENT_CHARS = 500


class ConversationController:
    def __init__(self, store: ConversationStore) -> None:
        self._store = store

    def list(self, user_id: str) -> ConversationList:
        return ConversationList(conversations=self._store.list_all(user_id))

    def create(self, user_id: str, payload: ConversationCreate) -> Conversation:
        return self._store.create(user_id, title=payload.title)

    def get_messages(self, user_id: str, conversation_id: str) -> MessageList:
        return MessageList(messages=self._store.get_messages(user_id, conversation_id))

    def delete(self, user_id: str, conversation_id: str) -> None:
        self._store.delete(user_id, conversation_id)

    def set_feedback(
        self,
        user_id: str,
        conversation_id: str,
        message_id: str,
        feedback: Feedback,
        *,
        request_id: str | None = None,
    ) -> Message:
        message = self._store.set_feedback(user_id, conversation_id, message_id, feedback)
        # Une ligne JSON par avis. answer_request_id relie l'avis au journal de la
        # question (Backend et AI Engine) qui a produit la réponse évaluée. L'identifiant du
        # message est celui de la base, pas celui de l'URL. Les caractères non ASCII sont échappés
        # (réglage par défaut de json.dumps) : un commentaire ne peut ni couper la ligne ni
        # envoyer une séquence de contrôle au terminal. Il se lit dans l'espace administrateur.
        trace = message.trace or {}
        logger.info(
            json.dumps(
                {
                    "event": "feedback",
                    "request_id": request_id,
                    "message_id": message.id,
                    "answer_request_id": trace.get("request_id"),
                    "rating": feedback.rating,
                    "reported": feedback.reported,
                    "comment": (feedback.comment or "")[:LOGGED_COMMENT_CHARS] or None,
                }
            )
        )
        return message
