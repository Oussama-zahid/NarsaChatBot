"""Schémas du contrat Backend ↔ AI Engine (docs/API_CONTRACT.md, v1.3).

Ces modèles servent dans les deux sens :
- construire la requête envoyée à `POST /v1/query` ;
- VALIDER la réponse reçue : si l'AI Engine renvoie un format inattendu, on le
  détecte ici, avec une erreur claire, plutôt que plus loin dans le code.

`extra="ignore"` : un champ ajouté plus tard par l'AI Engine ne casse pas le Backend.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["user", "assistant"]


class AIHistoryItem(BaseModel):
    role: Role
    content: str


class AIQueryOptions(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)


class AIQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None
    language: Literal["fr", "ar", "en", "auto"] = "auto"
    history: list[AIHistoryItem] = Field(default_factory=list)
    options: AIQueryOptions | None = None


class AISource(BaseModel):
    model_config = ConfigDict(extra="ignore")

    document: str
    excerpt: str | None = None
    score: float | None = None
    # Facultatif : lien vers la source, affiché par le Frontend s'il est fourni
    url: str | None = None


class AIQueryResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # Une réponse vide ou faite d'espaces est inexploitable : elle est refusée ici
    # (→ AI_ENGINE_INVALID_RESPONSE), le contrat imposant un message explicite.
    answer: str = Field(min_length=1)
    sources: list[AISource] = Field(default_factory=list)
    language: str | None = None
    confidence: float | None = None
    processing_time_ms: int | None = None
    # Trace réelle du traitement (étapes exécutées, durées mesurées, passages trouvés).
    # Le Backend ne l'interprète pas : il la relaie telle quelle au Frontend.
    trace: dict[str, Any] | None = None

    @field_validator("answer", mode="before")
    @classmethod
    def strip_answer(cls, value):
        return value.strip() if isinstance(value, str) else value


class AIHealthResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: Literal["ok", "degraded"]
    version: str | None = None
    index_loaded: bool | None = None
