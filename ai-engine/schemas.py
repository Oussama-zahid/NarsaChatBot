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


class TraceStep(BaseModel):
    # analysis : langue, relance, réécriture, sujets ; embedding : vecteur de la question ;
    # retrieval : similarité et reclassement ; validation : seuil, domaine, pertinence ;
    # selection : passages cités ; generation : réponse extractive ou rédigée par Claude
    name: Literal["analysis", "embedding", "retrieval", "validation", "selection", "generation"]
    duration_ms: float = Field(ge=0)


class TracePassage(BaseModel):
    document: str
    section: str
    score: float = Field(ge=0, le=1)
    cited: bool  # a servi à construire la réponse


class QueryTrace(BaseModel):
    """Ce que l'AI Engine a réellement fait : seules les étapes exécutées sont listées, avec leur durée mesurée."""

    request_id: str
    search_query: str  # texte réellement cherché : relance complétée, darija traduite, fautes corrigées
    rewritten: bool
    themes: list[str]
    outcome: Literal["small_talk", "answered", "not_found", "off_topic"]
    answer_mode: Literal["extractive", "generative"]
    # Modèle qui a rédigé la réponse (« qwen3:8b ») ; absent en mode extractif
    model: str | None = None
    min_score: float
    retrieved: int
    above_threshold: int
    on_topic: int
    passages: list[TracePassage]
    steps: list[TraceStep]
    total_ms: float


class QueryResponse(BaseModel):
    answer: str
    sources: list[Source]
    language: str
    confidence: float | None = Field(ge=0, le=1)
    processing_time_ms: int
    trace: QueryTrace | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    index_loaded: bool
    # generative : réponses rédigées par Claude ; extractive : passages cités tels quels
    answer_mode: Literal["extractive", "generative"]
