"""Point d'entrée du Backend : création et assemblage de l'application FastAPI.

Lancement (depuis backend/) :
    uvicorn app.main:app --reload --port 8000
"""

import json
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import chat, conversations
from app.clients.ai_engine_client import REQUEST_ID_HEADER, AIEngineClient
from app.core.config import APP_NAME, APP_VERSION, Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.services.conversation_store import ConversationStore

API_PREFIX = "/api"
# Identifiant accepté tel quel s'il est fourni par l'appelant ; sinon un nouveau est créé
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

logger = logging.getLogger("app.requests")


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
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "Authorization", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
    )
    register_exception_handlers(app)

    @app.middleware("http")
    async def request_id(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Un identifiant par requête, transmis à l'AI Engine, renvoyé et journalisé.

        Le même identifiant se retrouve ainsi dans le journal du Backend, dans celui
        de l'AI Engine et dans la trace affichée par le Frontend.
        """
        received = request.headers.get(REQUEST_ID_HEADER, "")
        request.state.request_id = received if _VALID_REQUEST_ID.fullmatch(received) else uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request.state.request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                }
            )
        )
        return response

    app.include_router(chat.router, prefix=API_PREFIX)
    app.include_router(conversations.router, prefix=API_PREFIX)
    return app


app = create_app()
