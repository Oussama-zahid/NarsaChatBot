"""Configuration de l'AI Engine : variables d'environnement, puis ai-engine/.env, puis selected/model.env.

Toute la configuration passe par l'objet `Settings` : aucun autre module ne lit
`os.environ` directement. Les valeurs par défaut conviennent au développement local.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Dossier ai-engine/, quel que soit le dossier depuis lequel le service est lancé
BASE_DIR = Path(__file__).resolve().parent
# Modèle retenu par l'entraînement continu (evaluation/select_model.py) : son index et ses réglages.
# Absent en développement : les valeurs par défaut ci-dessous s'appliquent.
SELECTED_DIR = BASE_DIR / "selected"
MODEL_FILE = SELECTED_DIR / "model.env"

APP_NAME = "NARSA Chatbot — AI Engine"
APP_VERSION = "0.11.0"


class Settings(BaseSettings):
    # Le dernier fichier l'emporte : .env peut corriger un réglage du modèle retenu
    model_config = SettingsConfigDict(
        env_file=(MODEL_FILE, BASE_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    log_level: str = "INFO"

    # Fiches de la base de connaissances (versionnées) et artefacts régénérables (non versionnés)
    knowledge_dir: Path = BASE_DIR / "knowledge"
    embeddings_dir: Path = BASE_DIR / "embeddings"
    models_dir: Path = BASE_DIR / "models"

    # Modèle d'embeddings : dépôt Hugging Face, version figée (commit) et fichier ONNX.
    # multilingual-e5-small, entraîné pour retrouver des documents à partir d'une question ;
    # version quantifiée (118 Mo) plutôt que complète (470 Mo) : voir evaluation/README.md.
    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_model_revision: str = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
    embedding_model_file: str = "onnx/model_qint8_avx512_vnni.onnx"
    # Préfixes exigés par les modèles e5 pour distinguer une question d'un passage à retrouver
    embedding_query_prefix: str = "query: "
    embedding_passage_prefix: str = "passage: "
    # Longueur maximale lue par le modèle, en tokens (512 pour e5)
    embedding_max_tokens: int = Field(default=512, ge=16, le=512)

    # Nombre de passages récupérés par défaut (la requête peut le changer : options.top_k)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    # Score minimal (similarité cosinus) pour qu'un passage soit jugé pertinent.
    # En dessous, l'AI Engine répond qu'il n'a rien trouvé plutôt que d'inventer.
    # Les scores e5 sont tassés (≈ 0,77 sans rapport, 0,81 à 0,92 pour une question du domaine).
    # Règle : le seuil le plus haut qui ne rejette aucune question du domaine du jeu dev
    # (voir evaluation/README.md). Il n'écarte que les questions très éloignées du sujet.
    rag_min_score: float = Field(default=0.80, ge=0, le=1)
    # Question sans aucun mot du domaine (permis, voiture, amende, رخصة…) : « rien trouvé »,
    # quel que soit le score. Écarte le hors sujet que le seuil laisse passer (nlp/text.py).
    rag_domain_filter: bool = True

    # Rédaction des réponses par Claude, facultative. Sans clé, mode extractif : l'AI Engine
    # cite les passages trouvés. La clé se met UNIQUEMENT dans ai-engine/.env (jamais versionné).
    # SecretStr : la clé n'apparaît ni dans les journaux ni dans les messages d'erreur.
    llm_api_key: SecretStr | None = None
    llm_model: str = "claude-opus-5-5"
    # Effort de raisonnement du modèle : « low » suffit pour reformuler quelques passages et
    # garde la réponse loin du délai du Backend (25 s)
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    llm_max_tokens: int = Field(default=4096, ge=256, le=32000)
    # Délai d'un appel à Claude, en secondes, sans nouvel essai : au-delà, réponse extractive.
    # Doit rester sous AI_ENGINE_TIMEOUT du Backend (25 s).
    llm_timeout: float = Field(default=20.0, gt=0, le=60)

    # Rédaction par un modèle local servi par Ollama, facultative : gratuite, et la question ne
    # quitte pas la machine. Adresse du serveur : http://localhost:11434 en local,
    # http://host.docker.internal:11434 depuis Docker. Vide : pas de modèle local.
    # Si une clé Claude est aussi configurée, c'est Claude qui rédige. Délai : LLM_TIMEOUT.
    ollama_url: str | None = None
    ollama_model: str = "qwen3:8b"

    @field_validator("llm_api_key", "ollama_url", mode="before")
    @classmethod
    def empty_means_none(cls, value: object) -> object:
        """`LLM_API_KEY=` (ligne vide de .env.example) : pas de clé, plutôt qu'une clé vide."""
        return value or None

    @field_validator("ollama_url")
    @classmethod
    def http_url(cls, value: str | None) -> str | None:
        """Une adresse HTTP, pas un chemin de fichier : erreur claire dès le démarrage."""
        if value is not None and not value.startswith(("http://", "https://")):
            raise ValueError("OLLAMA_URL doit commencer par http:// ou https://")
        return value

    @field_validator("knowledge_dir", "embeddings_dir", "models_dir")
    @classmethod
    def relative_to_ai_engine(cls, value: Path) -> Path:
        """Un chemin relatif (« ./knowledge » dans .env) part de ai-engine/, pas du dossier courant."""
        return value if value.is_absolute() else (BASE_DIR / value).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
