"""Schémas Frontend ↔ Backend de la page d'administration (lecture seule)."""

from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.auth import User
from app.schemas.conversation import Feedback, Source


class Totals(BaseModel):
    """Depuis la mise en service, quelle que soit la période choisie."""

    citizens: int
    admins: int
    conversations: int
    questions: int


class DayCount(BaseModel):
    day: date
    questions: int
    not_found: int


class NamedCount(BaseModel):
    name: str
    count: int


class Satisfaction(BaseModel):
    up: int
    down: int
    reported: int
    # Part des 👍 parmi les avis 👍 / 👎 ; None sans aucun avis
    rate: float | None


class Overview(BaseModel):
    days: int
    totals: Totals
    # Sur la période
    questions: int
    active_users: int
    # Part des questions du domaine qui ont reçu une réponse (salutations et hors sujet exclus)
    answer_rate: float | None
    average_response_ms: int | None
    satisfaction: Satisfaction
    per_day: list[DayCount]
    outcomes: list[NamedCount]
    # Fiches citées en premier dans les réponses : de quoi parlent les questions
    main_sources: list[NamedCount]
    languages: list[NamedCount]


class AdminQuestion(BaseModel):
    id: str
    asked_at: datetime
    question: str
    answer: str
    outcome: str | None
    language: str | None
    model: str | None
    response_ms: int | None
    sources: list[Source]
    feedback: Feedback | None
    user: User


class QuestionPage(BaseModel):
    questions: list[AdminQuestion]
    total: int
    page: int
    page_size: int


class AdminUser(User):
    last_login_at: datetime | None
    questions: int


class UserPage(BaseModel):
    users: list[AdminUser]
    total: int
    page: int
    page_size: int
