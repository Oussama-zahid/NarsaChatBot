"""Routes HTTP des conversations (et de l'avis porté sur une réponse), utilisées par
frontend/src/services/http/conversationApi.js."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import get_conversation_controller, get_request_id
from app.controllers.conversation_controller import ConversationController
from app.schemas.conversation import (
    Conversation,
    ConversationCreate,
    ConversationList,
    Feedback,
    Message,
    MessageList,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])

Controller = Annotated[ConversationController, Depends(get_conversation_controller)]
RequestId = Annotated[str | None, Depends(get_request_id)]
NOT_FOUND = {404: {"description": "Conversation introuvable"}}
FEEDBACK_ERRORS = {
    404: {"description": "Conversation ou message introuvable"},
    422: {"description": "Avis invalide, ou message qui n'est pas une réponse de l'assistant"},
}


@router.get("", response_model=ConversationList)
def list_conversations(controller: Controller) -> ConversationList:
    return controller.list()


@router.post("", response_model=Conversation, status_code=status.HTTP_201_CREATED)
def create_conversation(controller: Controller, payload: ConversationCreate | None = None) -> Conversation:
    return controller.create(payload or ConversationCreate())


@router.get("/{conversation_id}/messages", response_model=MessageList, responses=NOT_FOUND)
def get_messages(conversation_id: str, controller: Controller) -> MessageList:
    return controller.get_messages(conversation_id)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def delete_conversation(conversation_id: str, controller: Controller) -> Response:
    controller.delete(conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{conversation_id}/messages/{message_id}/feedback", response_model=Message, responses=FEEDBACK_ERRORS)
def set_feedback(
    conversation_id: str, message_id: str, payload: Feedback, controller: Controller, request_id: RequestId
) -> Message:
    """Enregistre l'avis de l'utilisateur sur une réponse (remplace l'avis précédent)."""
    return controller.set_feedback(conversation_id, message_id, payload, request_id=request_id)
