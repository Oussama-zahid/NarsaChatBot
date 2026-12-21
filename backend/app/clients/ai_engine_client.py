"""Client HTTP vers l'AI Engine — le SEUL module qui communique avec lui.

Rôle : envoyer les requêtes du contrat (docs/API_CONTRACT.md) et traduire chaque
problème technique (réseau, délai, statut HTTP, JSON invalide) en exception métier
de app.core.exceptions. Les couches supérieures ne voient jamais d'objet httpx.
"""

import logging
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.exceptions import (
    AIEngineError,
    AIEngineInvalidResponseError,
    AIEngineTimeoutError,
    AIEngineUnavailableError,
)
from app.schemas.ai_engine import AIHealthResponse, AIQueryRequest, AIQueryResponse

logger = logging.getLogger(__name__)

QUERY_PATH = "/v1/query"
HEALTH_PATH = "/v1/health"
REQUEST_ID_HEADER = "X-Request-ID"

ResponseModel = TypeVar("ResponseModel", bound=BaseModel)


class AIEngineClient:
    def __init__(self, http_client: httpx.AsyncClient, *, timeout: float, health_timeout: float) -> None:
        # http_client est créé une seule fois au démarrage (main.py) avec base_url = AI_ENGINE_URL :
        # les connexions TCP sont réutilisées d'une requête à l'autre.
        self._http = http_client
        self._timeout = timeout
        self._health_timeout = health_timeout

    async def query(self, payload: AIQueryRequest, *, request_id: str | None = None) -> AIQueryResponse:
        """POST /v1/query : pose une question et renvoie la réponse validée.

        request_id est transmis dans l'en-tête X-Request-ID : l'AI Engine le reprend
        dans son journal et dans la trace, ce qui relie les journaux des deux services.
        """
        headers = {REQUEST_ID_HEADER: request_id} if request_id else None
        response = await self._send(
            "POST", QUERY_PATH, json=payload.model_dump(exclude_none=True), timeout=self._timeout, headers=headers
        )
        return self._parse(response, AIQueryResponse)

    async def health(self) -> AIHealthResponse:
        """GET /v1/health : état de l'AI Engine (délai court)."""
        response = await self._send("GET", HEALTH_PATH, timeout=self._health_timeout)
        return self._parse(response, AIHealthResponse)

    async def _send(
        self, method: str, path: str, *, timeout: float, json: dict | None = None, headers: dict | None = None
    ) -> httpx.Response:
        try:
            response = await self._http.request(method, path, json=json, timeout=timeout, headers=headers)
        except httpx.TimeoutException as exc:
            # Doit être testé AVANT TransportError, dont il est une sous-classe
            raise AIEngineTimeoutError(detail=f"{method} {path}: délai de {timeout}s dépassé") from exc
        except httpx.TransportError as exc:
            # Connexion refusée, DNS, connexion coupée… : le service est injoignable
            raise AIEngineUnavailableError(detail=f"{method} {path}: {exc.__class__.__name__}: {exc}") from exc

        if response.status_code == 503:
            # Contrat : 503 NOT_READY = index ou modèle pas encore chargé
            raise AIEngineUnavailableError(detail=f"{method} {path}: 503 {response.text[:200]}")
        if response.is_error:
            # 4xx : le Backend a déjà validé l'entrée, donc désaccord de contrat → 502
            raise AIEngineError(detail=f"{method} {path}: {response.status_code} {response.text[:200]}")
        return response

    @staticmethod
    def _parse(response: httpx.Response, model: type[ResponseModel]) -> ResponseModel:
        try:
            data = response.json()
        except ValueError as exc:
            raise AIEngineInvalidResponseError(detail=f"JSON illisible : {response.text[:200]!r}") from exc
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            raise AIEngineInvalidResponseError(
                detail=f"réponse non conforme à {model.__name__} : {exc.error_count()} erreur(s)"
            ) from exc
