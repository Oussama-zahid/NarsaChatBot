"""Point d'entrée du Backend : création et assemblage de l'application FastAPI.

Lancement (depuis backend/) :
    uvicorn app.main:app --reload --port 8000
"""

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import chat, conversations
from app.clients.ai_engine_client import AIEngineClient
from app.core.config import APP_NAME, APP_VERSION, Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.services.conversation_store import ConversationStore

API_PREFIX = "/api"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Démarrage : UN client HTTP partagé (pool de connexions) et UN stockage
        async with httpx.AsyncClient(base_url=settings.ai_engine_url) as http_client:
            app.state.ai_engine_client = AIEngineClient(
                http_client,
                timeout=settings.ai_engine_timeout,
                health_timeout=settings.ai_engine_health_timeout,
            )
            app.state.conversation_store = ConversationStore()
            yield
        # Arrêt : la sortie du « async with » ferme proprement les connexions

    app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "Authorization"],
    )
    register_exception_handlers(app)

    app.include_router(chat.router, prefix=API_PREFIX)
    app.include_router(conversations.router, prefix=API_PREFIX)
    return app


app = create_app()
