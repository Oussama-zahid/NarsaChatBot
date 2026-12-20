"""Schémas du contrat Backend ↔ AI Engine (docs/API_CONTRACT.md).

Miroir de backend/app/schemas/ai_engine.py, vu du côté du fournisseur : ici on valide
la requête reçue et on garantit le format de la réponse envoyée au Backend.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

# Une question faite uniquement d'espaces est refusée comme une question vide
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class QueryOptions(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)


class QueryRequest(BaseModel):
    question: Question
    session_id: str | None = None
    language: Literal["fr", "ar", "en", "auto"] = "auto"
    history: list[HistoryItem] = Field(default_factory=list)
    options: QueryOptions | None = None


class Source(BaseModel):
    document: str
    excerpt: str
    score: float = Field(ge=0, le=1)
    # Lien vers la source, affiché par le Frontend (null si la fiche n'en cite aucun)
    url: str | None = None


class QueryResponse(BaseModel):
    answer: str
    sources: list[Source]
    language: str
    confidence: float | None = Field(ge=0, le=1)
    processing_time_ms: int


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    index_loaded: bool
    # generative : réponses rédigées par Claude ; extractive : passages cités tels quels
    answer_mode: Literal["extractive", "generative"]
