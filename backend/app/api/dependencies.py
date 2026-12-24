"""Injection de dépendances : comment les routes obtiennent leurs controllers et leur utilisateur.

Les objets à longue durée de vie (client HTTP, accès à la base) sont créés une seule fois
dans le lifespan de main.py et rangés dans `app.state`. Ces fonctions les récupèrent
pour chaque requête. Dans les tests, on remplace `get_ai_engine_client` via
`app.dependency_overrides` pour simuler l'AI Engine sans réseau.
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Engine

from app.clients.ai_engine_client import AIEngineClient
from app.controllers.auth_controller import AuthController
from app.controllers.chat_controller import ChatController
from app.controllers.conversation_controller import ConversationController
from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError
from app.core.metrics import Metrics
from app.schemas.auth import User
from app.services.chat_service import ChatService
from app.services.conversation_store import ConversationStore
from app.services.statistics import StatisticsService

# auto_error=False : c'est AuthController qui répond 401, au format d'erreur commun
_bearer = HTTPBearer(auto_error=False)


def get_ai_engine_client(request: Request) -> AIEngineClient:
    return request.app.state.ai_engine_client


def get_db_engine(request: Request) -> Engine:
    return request.app.state.db_engine


def get_conversation_store(request: Request) -> ConversationStore:
    return request.app.state.conversation_store


def get_statistics(request: Request) -> StatisticsService:
    return request.app.state.statistics


def get_metrics(request: Request) -> Metrics:
    return request.app.state.metrics


def get_request_id(request: Request) -> str | None:
    """Identifiant de la requête en cours, fixé par le middleware de main.py."""
    return getattr(request.state, "request_id", None)


def get_auth_controller(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> AuthController:
    return AuthController(request.app.state.user_store, request.app.state.attempt_limiter, settings)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    auth: Annotated[AuthController, Depends(get_auth_controller)],
) -> User:
    """Compte connecté, relu en base à chaque requête ; 401 sinon."""
    return auth.authenticate(credentials.credentials if credentials else None)


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise ForbiddenError(detail=f"user={user.id}")
    return user


def get_chat_controller(
    settings: Annotated[Settings, Depends(get_settings)],
    ai_client: Annotated[AIEngineClient, Depends(get_ai_engine_client)],
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
    db_engine: Annotated[Engine, Depends(get_db_engine)],
    metrics: Annotated[Metrics, Depends(get_metrics)],
) -> ChatController:
    chat_service = ChatService(ai_client, history_max=settings.chat_history_max)
    return ChatController(chat_service, store, db_engine, metrics)


def get_conversation_controller(
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
) -> ConversationController:
    return ConversationController(store)
