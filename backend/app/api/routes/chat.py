"""Routes HTTP du chat. Rôle limité à : chemin, méthode, schémas, codes de statut.

La validation du corps est faite automatiquement par FastAPI grâce au type
`ChatMessageRequest` ; une erreur donne 422 VALIDATION_ERROR (voir core/exceptions.py).
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_chat_controller, get_request_id
from app.controllers.chat_controller import ChatController
from app.schemas.chat import ChatMessageRequest, ChatMessageResponse, HealthResponse

router = APIRouter(prefix="/chat", tags=["chat"])

Controller = Annotated[ChatController, Depends(get_chat_controller)]
RequestId = Annotated[str | None, Depends(get_request_id)]

ERROR_RESPONSES = {
    404: {"description": "Conversation introuvable"},
    422: {"description": "Données invalides (message vide, trop long…)"},
    502: {"description": "Erreur ou réponse invalide de l'AI Engine"},
    503: {"description": "AI Engine indisponible"},
    504: {"description": "AI Engine trop lent (timeout)"},
}


@router.post("/message", response_model=ChatMessageResponse, responses=ERROR_RESPONSES)
async def send_message(
    payload: ChatMessageRequest, controller: Controller, request_id: RequestId
) -> ChatMessageResponse:
    """Transmet la question à l'AI Engine et renvoie sa réponse au Frontend."""
    return await controller.send_message(payload, request_id=request_id)


@router.get("/health", response_model=HealthResponse)
async def health(controller: Controller) -> HealthResponse:
    """État du Backend et de l'AI Engine. Toujours 200 si le Backend répond."""
    return await controller.health()
