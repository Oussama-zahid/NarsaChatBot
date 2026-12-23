"""Exceptions métier et conversion en réponses HTTP.

Les couches basses (client AI, services) lèvent des `AppError` sans rien savoir de
HTTP. Les handlers enregistrés dans `main.py` les transforment toutes au même format,
celui de docs/API_CONTRACT.md :

    { "error": { "code": "AI_ENGINE_TIMEOUT", "message": "..." } }

Le détail technique (URL interne, trace) est journalisé, jamais renvoyé au navigateur.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Classe de base : chaque sous-classe fixe son statut HTTP, son code et son message."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = "INTERNAL_ERROR"
    message: str = "Une erreur interne est survenue."
    headers: dict[str, str] | None = None

    def __init__(self, message: str | None = None, *, detail: str | None = None) -> None:
        self.message = message or self.message
        # Détail technique : pour les logs uniquement
        self.detail = detail
        super().__init__(self.message)


class NotAuthenticatedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "NOT_AUTHENTICATED"
    message = "Connectez-vous pour continuer."
    headers = {"WWW-Authenticate": "Bearer"}


class InvalidCredentialsError(AppError):
    # Même réponse pour un compte inconnu et un mauvais mot de passe : ne révèle pas qui est inscrit
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "INVALID_CREDENTIALS"
    message = "Adresse e-mail ou mot de passe incorrect."
    headers = {"WWW-Authenticate": "Bearer"}


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FORBIDDEN"
    message = "Cette page est réservée aux administrateurs."


class InvalidAdminCodeError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "INVALID_ADMIN_CODE"
    message = "Le code administrateur est incorrect."


class EmailAlreadyUsedError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "EMAIL_ALREADY_USED"
    message = "Un compte existe déjà avec cette adresse e-mail."


class TooManyAttemptsError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "TOO_MANY_ATTEMPTS"
    message = "Trop de tentatives. Réessayez dans quelques minutes."


class ConversationNotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "CONVERSATION_NOT_FOUND"
    message = "Conversation introuvable."


class MessageNotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "MESSAGE_NOT_FOUND"
    message = "Message introuvable."


class FeedbackNotAllowedError(AppError):
    status_code = 422  # constante renommée selon les versions de Starlette : valeur explicite
    code = "FEEDBACK_NOT_ALLOWED"
    message = "Seules les réponses de l'assistant peuvent être évaluées."


class AIEngineUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "AI_ENGINE_UNAVAILABLE"
    message = "Le service de réponse est momentanément indisponible."


class AIEngineTimeoutError(AppError):
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    code = "AI_ENGINE_TIMEOUT"
    message = "Le service de réponse met trop de temps à répondre."


class AIEngineError(AppError):
    status_code = status.HTTP_502_BAD_GATEWAY
    code = "AI_ENGINE_ERROR"
    message = "Le service de réponse a rencontré une erreur."


class AIEngineInvalidResponseError(AppError):
    status_code = status.HTTP_502_BAD_GATEWAY
    code = "AI_ENGINE_INVALID_RESPONSE"
    message = "Le service de réponse a renvoyé une réponse invalide."


def error_body(code: str, message: str, details: list | None = None) -> dict:
    error: dict = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {"error": error}


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    log = logger.error if exc.status_code >= 500 else logger.info
    log("%s %s -> %s %s (%s)", request.method, request.url.path, exc.status_code, exc.code, exc.detail or "-")
    return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message), headers=exc.headers)


async def database_error_handler(request: Request, exc: DBAPIError) -> JSONResponse:
    # exc.orig : le message du pilote, sans la requête SQL ni ses paramètres (données personnelles)
    logger.error("Base de données indisponible sur %s %s : %s", request.method, request.url.path, exc.orig)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=error_body("DATABASE_UNAVAILABLE", "La base de données est momentanément indisponible."),
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # On garde l'emplacement et le type de chaque erreur (utile au développeur du Frontend),
    # sans renvoyer la valeur reçue.
    details = [
        {"field": ".".join(str(part) for part in err.get("loc", ()) if part != "body"), "type": err.get("type")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,  # constante renommée selon les versions de Starlette : valeur explicite
        content=error_body("VALIDATION_ERROR", "Les données envoyées sont invalides.", details),
    )


# Erreurs levées par le framework lui-même : code et message français génériques
# (le texte d'origine, en anglais et technique, n'est que journalisé).
FRAMEWORK_ERRORS = {
    400: ("INVALID_REQUEST", "La requête est mal formée."),  # ex. corps non décodable en UTF-8
    404: ("NOT_FOUND", "Ressource introuvable."),
    405: ("METHOD_NOT_ALLOWED", "Méthode HTTP non autorisée pour cette ressource."),
}


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code, message = FRAMEWORK_ERRORS.get(exc.status_code, ("HTTP_ERROR", "Requête refusée."))
    logger.info("%s %s -> %s %s (%s)", request.method, request.url.path, exc.status_code, code, exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(code, message),
        headers=getattr(exc, "headers", None),
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Erreur non gérée sur %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_body("INTERNAL_ERROR", "Une erreur interne est survenue."),
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(OperationalError, database_error_handler)
    app.add_exception_handler(InterfaceError, database_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
