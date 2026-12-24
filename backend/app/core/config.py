"""Configuration du Backend, lue depuis les variables d'environnement (et backend/.env).

Toute la configuration passe par l'objet `Settings` : aucun autre module ne lit
`os.environ` directement. Les valeurs par défaut conviennent au développement local.
"""

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/.env, quel que soit le dossier depuis lequel le serveur est lancé
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

APP_NAME = "NARSA Chatbot — Backend"
APP_VERSION = "0.4.0"

JWT_SECRET_MIN_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_port: int = 8000
    # Commit dont l'image est issue, inscrit à la construction (voir Dockerfile et GET /api/metrics)
    app_revision: str = "local"
    log_level: str = "INFO"

    # Chaîne séparée par des virgules : "http://localhost:5173,http://127.0.0.1:5173"
    cors_origins: str = "http://localhost:5173"

    ai_engine_url: str = "http://localhost:8001"
    # Doit rester inférieur au délai du Frontend (VITE_API_TIMEOUT_MS = 30 s) pour que
    # le navigateur reçoive une erreur propre du Backend plutôt que son propre timeout.
    ai_engine_timeout: float = Field(default=25.0, gt=0)
    ai_engine_health_timeout: float = Field(default=3.0, gt=0)

    # Nombre maximal de messages d'historique transmis à l'AI Engine
    chat_history_max: int = Field(default=10, ge=0, le=50)

    # Base de données : par défaut, le SQL Server de docker-compose.yml vu depuis cette machine
    db_host: str = "localhost"
    db_port: int = 14333
    db_name: str = "NarsaChatbot"
    db_user: str = "narsa_app"
    db_password: SecretStr = SecretStr("")
    # Remplace les réglages ci-dessus s'il est fourni (tests : « sqlite:// », en mémoire)
    database_url: str = ""

    # Clé de signature des jetons de connexion. Absente : clé tirée au hasard à chaque démarrage,
    # donc tout le monde est déconnecté quand le serveur redémarre.
    jwt_secret: SecretStr = Field(default_factory=lambda: SecretStr(secrets.token_hex(32)))
    jwt_lifetime_hours: float = Field(default=8.0, gt=0)
    # Code demandé à l'inscription d'un administrateur. Vide : aucune inscription d'administrateur.
    admin_signup_code: SecretStr = SecretStr("")

    @field_validator("jwt_secret")
    @classmethod
    def long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < JWT_SECRET_MIN_LENGTH:
            raise ValueError(f"JWT_SECRET doit contenir au moins {JWT_SECRET_MIN_LENGTH} caractères")
        return value

    @field_validator("ai_engine_url")
    @classmethod
    def strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Instance unique (mise en cache) : le fichier .env n'est lu qu'une fois."""
    return Settings()
