"""Schémas Frontend ↔ Backend pour l'envoi d'un message et le health check.

La requête reprend exactement le corps construit par
frontend/src/services/http/mappers.js (toSendMessagePayload) :
    { "conversation_id": "...", "message": "...", "history": [{ "role", "content" }] }
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.conversation import Conversation, Message

MAX_MESSAGE_LENGTH = 2000  # aligné sur le Frontend (MAX_MESSAGE_LENGTH) et le contrat AI
MAX_HISTORY_ITEMS = 50  # limite d'entrée ; seuls CHAT_HISTORY_MAX éléments sont transmis


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=10_000)


class ChatMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    conversation_id: str | None = Field(default=None, max_length=100)
    history: list[HistoryItem] = Field(default_factory=list, max_length=MAX_HISTORY_ITEMS)

    # mode="before" : on nettoie AVANT le contrôle de longueur, donc "   " devient ""
    # et est refusé par min_length=1.
    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("conversation_id", mode="before")
    @classmethod
    def blank_id_to_none(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class ChatMetadata(BaseModel):
    language: str | None = None
    confidence: float | None = None
    processing_time_ms: int | None = None
    # Même identifiant dans les journaux du Backend et de l'AI Engine (en-tête X-Request-ID)
    request_id: str | None = None


class ChatMessageResponse(BaseModel):
    conversation_id: str
    message: Message  # réponse de l'assistant (lue par mappers.toChatResponse)
    user_message: Message
    conversation: Conversation
    metadata: ChatMetadata


ServiceStatus = Literal["up", "degraded", "down"]


class ServiceHealth(BaseModel):
    status: ServiceStatus
    version: str | None = None
    detail: str | None = None
    latency_ms: int | None = None


class HealthServices(BaseModel):
    backend: ServiceHealth
    ai_engine: ServiceHealth
    database: ServiceHealth


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    services: HealthServices
