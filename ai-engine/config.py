"""Configuration de l'AI Engine, lue depuis les variables d'environnement (et ai-engine/.env).

Toute la configuration passe par l'objet `Settings` : aucun autre module ne lit
`os.environ` directement. Les valeurs par défaut conviennent au développement local.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Dossier ai-engine/, quel que soit le dossier depuis lequel le service est lancé
BASE_DIR = Path(__file__).resolve().parent

APP_NAME = "NARSA Chatbot — AI Engine"
APP_VERSION = "0.2.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    log_level: str = "INFO"

    # Fiches de la base de connaissances (versionnées) et artefacts régénérables (non versionnés)
    knowledge_dir: Path = BASE_DIR / "knowledge"
    embeddings_dir: Path = BASE_DIR / "embeddings"
    models_dir: Path = BASE_DIR / "models"

    # Modèle d'embeddings : dépôt Hugging Face, version figée (commit) et fichier ONNX.
    # La version quantifiée (118 Mo) remplace le modèle complet (470 Mo) : voir evaluation/README.md.
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_model_revision: str = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
    embedding_model_file: str = "onnx/model_quint8_avx2.onnx"

    # Nombre de passages récupérés par défaut (la requête peut le changer : options.top_k)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    # Score minimal (similarité cosinus) pour qu'un passage soit jugé pertinent.
    # En dessous, l'AI Engine répond qu'il n'a rien trouvé plutôt que d'inventer.
    # 0,45 : aucune question du domaine rejetée sur le jeu d'évaluation (voir evaluation/README.md).
    rag_min_score: float = Field(default=0.45, ge=0, le=1)

    @field_validator("knowledge_dir", "embeddings_dir", "models_dir")
    @classmethod
    def relative_to_ai_engine(cls, value: Path) -> Path:
        """Un chemin relatif (« ./knowledge » dans .env) part de ai-engine/, pas du dossier courant."""
        return value if value.is_absolute() else (BASE_DIR / value).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
