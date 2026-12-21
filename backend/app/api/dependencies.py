"""Injection de dépendances : comment les routes obtiennent leurs controllers.

Les objets à longue durée de vie (client HTTP, stockage) sont créés une seule fois
dans le lifespan de main.py et rangés dans `app.state`. Ces fonctions les récupèrent
pour chaque requête. Dans les tests, on remplace `get_ai_engine_client` via
`app.dependency_overrides` pour simuler l'AI Engine sans réseau.
"""

from typing import Annotated

from fastapi import Depends, Request

from app.clients.ai_engine_client import AIEngineClient
from app.controllers.chat_controller import ChatController
from app.controllers.conversation_controller import ConversationController
from app.core.config import Settings, get_settings
from app.services.chat_service import ChatService
from app.services.conversation_store import ConversationStore


def get_ai_engine_client(request: Request) -> AIEngineClient:
    return request.app.state.ai_engine_client


def get_conversation_store(request: Request) -> ConversationStore:
    return request.app.state.conversation_store


def get_request_id(request: Request) -> str | None:
    """Identifiant de la requête en cours, fixé par le middleware de main.py."""
    return getattr(request.state, "request_id", None)


def get_chat_controller(
    settings: Annotated[Settings, Depends(get_settings)],
    ai_client: Annotated[AIEngineClient, Depends(get_ai_engine_client)],
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
) -> ChatController:
    chat_service = ChatService(ai_client, history_max=settings.chat_history_max)
    return ChatController(chat_service, store)


def get_conversation_controller(
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
) -> ConversationController:
    return ConversationController(store)
