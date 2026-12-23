"""Schémas Frontend ↔ Backend pour les conversations et les messages.

Les noms de champs (snake_case) correspondent à ceux que lit
frontend/src/services/http/mappers.js : id, title, created_at, updated_at,
role, content, sources[].title / url / excerpt, trace, feedback.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Source(BaseModel):
    title: str
    url: str | None = None
    excerpt: str | None = None
    score: float | None = None


FEEDBACK_COMMENT_MAX_LENGTH = 1000


class Feedback(BaseModel):
    """Avis de l'utilisateur sur une réponse : 👍 / 👎 et signalement d'une réponse incorrecte."""

    rating: Literal["up", "down"] | None = None
    reported: bool = False
    comment: str | None = Field(default=None, max_length=FEEDBACK_COMMENT_MAX_LENGTH)

    @field_validator("comment", mode="before")
    @classmethod
    def blank_comment_to_none(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class Message(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    sources: list[Source] = Field(default_factory=list)
    # Réponses de l'assistant uniquement : trace relayée depuis l'AI Engine et avis reçu
    trace: dict[str, Any] | None = None
    feedback: Feedback | None = None


class Conversation(BaseModel):
    id: str
    title: str | None = None
    created_at: datetime
    updated_at: datetime


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)

    @field_validator("title")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ConversationList(BaseModel):
    conversations: list[Conversation]


class MessageList(BaseModel):
    messages: list[Message]
