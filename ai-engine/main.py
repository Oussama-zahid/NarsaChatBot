"""Point d'entrée de l'AI Engine du NARSA Chatbot.

Le contrat d'échange avec le Backend est décrit dans docs/API_CONTRACT.md.

Lancement (depuis ai-engine/) :
    uvicorn main:app --port 8001

Au premier démarrage, le modèle d'embeddings est téléchargé dans models/ et l'index
construit dans embeddings/ ; les démarrages suivants les réutilisent.
"""

import json
import logging
import re
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from config import APP_NAME, APP_VERSION, get_settings
from rag.engine import AnswerTrace, RagEngine, create_engine
from schemas import HealthResponse, QueryRequest, QueryResponse, QueryTrace, Source, TracePassage, TraceStep

logger = logging.getLogger("ai_engine")
router = APIRouter(prefix="/v1")

# Identifiant de requête transmis par le Backend (en-tête X-Request-ID), sinon créé ici
REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
# Longueur de la question gardée dans le journal
LOGGED_QUESTION_CHARS = 200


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
def query(request: Request, body: QueryRequest, engine: Annotated[RagEngine, Depends(get_engine)]) -> QueryResponse:
    started = time.perf_counter()
    result = engine.answer(
        body.question,
        previous_questions=[item.content for item in body.history if item.role == "user"],
        language=None if body.language == "auto" else body.language,
        top_k=body.options.top_k if body.options else get_settings().rag_top_k,
    )
    processing_time_ms = round((time.perf_counter() - started) * 1000)
    trace = to_trace(result.trace, request.state.request_id, engine.min_score)
    log_query(body.question, result.language, trace, processing_time_ms)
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
        processing_time_ms=processing_time_ms,
        trace=trace,
    )


def to_trace(trace: AnswerTrace, request_id: str, min_score: float) -> QueryTrace:
    return QueryTrace(
        request_id=request_id,
        search_query=trace.search_query,
        rewritten=trace.rewritten,
        themes=list(trace.themes),
        outcome=trace.outcome,
        answer_mode=trace.answer_mode,
        model=trace.model,
        min_score=min_score,
        retrieved=trace.retrieved,
        above_threshold=trace.above_threshold,
        on_topic=trace.on_topic,
        passages=[
            TracePassage(
                document=item.document_label,
                section=item.section,
                score=min(max(item.score, 0.0), 1.0),
                cited=item.cited,
            )
            for item in trace.passages
        ],
        steps=[TraceStep(name=step.name, duration_ms=step.duration_ms) for step in trace.steps],
        total_ms=round(trace.total_ms, 2),
    )


def log_query(question: str, language: str, trace: QueryTrace, processing_time_ms: int) -> None:
    """Une ligne JSON par question : ce qui a été cherché, trouvé, retenu, et le temps de chaque étape."""
    record = {
        "event": "query",
        "request_id": trace.request_id,
        "question": question[:LOGGED_QUESTION_CHARS],
        "language": language,
        "search_query": trace.search_query[:LOGGED_QUESTION_CHARS],
        "rewritten": trace.rewritten,
        "themes": trace.themes,
        "outcome": trace.outcome,
        "answer_mode": trace.answer_mode,
        "model": trace.model,
        "retrieved": trace.retrieved,
        "above_threshold": trace.above_threshold,
        "on_topic": trace.on_topic,
        "top_scores": [round(item.score, 3) for item in trace.passages[:3]],
        "cited": [f"{item.document.split(' — ')[0]} / {item.section}" for item in trace.passages if item.cited],
        "steps_ms": {step.name: step.duration_ms for step in trace.steps},
        "total_ms": processing_time_ms,
        "cache": "none",  # aucun cache de réponses : chaque question est réellement traitée
    }
    logger.info(json.dumps(record, ensure_ascii=False))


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
        # Modèle local : chargé en mémoire en arrière-plan, sans retarder le démarrage
        warm_up = getattr(getattr(app.state.engine, "generator", None), "warm_up", None)
        if warm_up is not None:
            threading.Thread(target=warm_up, name="llm-warm-up", daemon=True).start()
        yield

    app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
    app.include_router(router)

    @app.middleware("http")
    async def request_id(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Relie les journaux du Backend et de l'AI Engine : même identifiant pour une même question."""
        received = request.headers.get(REQUEST_ID_HEADER, "")
        request.state.request_id = received if _VALID_REQUEST_ID.fullmatch(received) else uuid.uuid4().hex
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        return response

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
