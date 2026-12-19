"""Point d'entrée de l'AI Engine du NARSA Chatbot.

Le contrat d'échange avec le Backend est décrit dans docs/API_CONTRACT.md.

Lancement (depuis ai-engine/) :
    uvicorn main:app --port 8001

Au premier démarrage, le modèle d'embeddings est téléchargé dans models/ et l'index
construit dans embeddings/ ; les démarrages suivants les réutilisent.
"""

import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from config import APP_NAME, APP_VERSION, get_settings
from rag.engine import RagEngine, create_engine
from schemas import HealthResponse, QueryRequest, QueryResponse, Source

logger = logging.getLogger("ai_engine")
router = APIRouter(prefix="/v1")


class EngineNotReadyError(Exception):
    """L'index n'a pas pu être chargé au démarrage."""


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Format d'erreur commun du contrat : {"error": {"code", "message"}}."""
    return JSONResponse(status_code=status_code, content={"error": {"code": code, "message": message}})


def get_engine(request: Request) -> RagEngine:
    engine = request.app.state.engine
    if engine is None:
        raise EngineNotReadyError
    return engine


@router.get("/health")
def health(request: Request) -> HealthResponse:
    engine: RagEngine | None = request.app.state.engine
    return HealthResponse(
        status="ok" if engine is not None else "degraded",
        version=APP_VERSION,
        index_loaded=engine is not None,
        # Sans index, aucune question n'obtient de réponse : le mode n'a pas de sens
        answer_mode=engine.answer_mode if engine is not None else "extractive",
    )


# Fonction synchrone : FastAPI l'exécute dans un thread, le calcul du vecteur ne bloque pas le serveur
@router.post("/query")
def query(body: QueryRequest, engine: Annotated[RagEngine, Depends(get_engine)]) -> QueryResponse:
    started = time.perf_counter()
    result = engine.answer(
        body.question,
        previous_questions=[item.content for item in body.history if item.role == "user"],
        language=None if body.language == "auto" else body.language,
        top_k=body.options.top_k if body.options else get_settings().rag_top_k,
    )
    return QueryResponse(
        answer=result.answer,
        sources=[
            Source(
                document=item.passage.document_label,
                excerpt=item.passage.text,
                score=round(min(max(item.score, 0.0), 1.0), 3),
                url=item.passage.url,
            )
            for item in result.sources
        ],
        language=result.language,
        confidence=result.confidence,
        processing_time_ms=round((time.perf_counter() - started) * 1000),
    )


def create_app(engine_factory: Callable[[], RagEngine] = create_engine) -> FastAPI:
    """`engine_factory` construit le moteur au démarrage ; les tests en passent un faux."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=get_settings().log_level, format="%(levelname)s %(name)s : %(message)s")
        app.state.engine = None
        try:
            # Téléchargement du modèle et calcul de l'index : hors de la boucle asynchrone
            app.state.engine = await run_in_threadpool(engine_factory)
        except Exception:
            # Le service reste joignable : /v1/health répond « degraded » et /v1/query 503
            logger.exception("Index non chargé : l'AI Engine démarre en mode dégradé")
        yield

    app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
    app.include_router(router)

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        if any(error.get("type") == "json_invalid" for error in errors):
            return error_response(400, "INVALID_REQUEST", "Le corps de la requête n'est pas un JSON valide.")
        first = errors[0]
        field = ".".join(str(part) for part in first.get("loc", ()) if part != "body") or "body"
        if first.get("type") == "missing":
            return error_response(400, "INVALID_REQUEST", f"Le champ '{field}' est obligatoire.")
        return error_response(422, "VALIDATION_ERROR", f"Champ '{field}' invalide : {first.get('msg')}")

    @app.exception_handler(EngineNotReadyError)
    async def on_not_ready(_: Request, __: EngineNotReadyError) -> JSONResponse:
        return error_response(503, "NOT_READY", "L'index de recherche n'est pas chargé.")

    @app.exception_handler(Exception)
    async def on_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Erreur inattendue", exc_info=exc)
        return error_response(500, "INTERNAL_ERROR", "Erreur interne de l'AI Engine.")

    return app


app = create_app()
