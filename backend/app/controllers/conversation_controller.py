"""Cas d'usage des conversations (historique affiché dans la barre latérale du Frontend)."""

from app.schemas.conversation import Conversation, ConversationCreate, ConversationList, MessageList
from app.services.conversation_store import ConversationStore


class ConversationController:
    def __init__(self, store: ConversationStore) -> None:
        self._store = store

    def list(self) -> ConversationList:
        return ConversationList(conversations=self._store.list_all())

    def create(self, payload: ConversationCreate) -> Conversation:
        return self._store.create(title=payload.title)

    def get_messages(self, conversation_id: str) -> MessageList:
        return MessageList(messages=self._store.get_messages(conversation_id))

    def delete(self, conversation_id: str) -> None:
        self._store.delete(conversation_id)
