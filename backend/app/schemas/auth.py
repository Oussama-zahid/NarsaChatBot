"""Schémas Frontend ↔ Backend pour l'inscription, la connexion et le compte connecté."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator

Role = Literal["citizen", "admin"]

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128


def _normalize_email(value: str) -> str:
    """Contrôle volontairement simple : seul un courriel envoyé prouverait que l'adresse existe."""
    value = value.strip().lower()
    local, _, domain = value.partition("@")
    valid = local and "." in domain.strip(".") and "@" not in domain and not any(char.isspace() for char in value)
    if not valid:
        raise ValueError("adresse e-mail invalide")
    return value


Email = Annotated[str, Field(max_length=254), AfterValidator(_normalize_email)]


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: Email
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    role: Role = "citizen"
    # Exigé pour le rôle « admin » : ADMIN_SIGNUP_CODE, défini dans le .env du serveur
    admin_code: str | None = Field(default=None, max_length=200)

    @field_validator("full_name", mode="before")
    @classmethod
    def collapse_spaces(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class User(BaseModel):
    id: str
    full_name: str
    email: str
    role: Role
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: User
