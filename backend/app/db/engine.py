"""Connexion à la base de données : création du moteur SQLAlchemy et des tables."""

import json
import logging
import time

from sqlalchemy import URL, Engine, create_engine, make_url, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.models import Base
from app.schemas.chat import ServiceHealth

LOGIN_TIMEOUT_S = 3
QUERY_TIMEOUT_S = 15
# Connexions gardées ouvertes, et connexions en plus pendant une pointe : 40 en tout, autant que de
# requêtes traitées en même temps (threads de FastAPI), donc aucune n'attend. Avec les 5 gardées par
# défaut, une minute de test de charge en ouvrait 708, contre 81 ; et c'est l'ouverture qui échoue
# en premier quand la machine manque de mémoire.
POOL_SIZE = 20
POOL_OVERFLOW = 20
# Au démarrage, la base peut n'accepter les connexions qu'après quelques secondes : au pire, une
# minute d'attente (10 essais de LOGIN_TIMEOUT_S, séparés de 3 s), puis le démarrage échoue
STARTUP_ATTEMPTS = 10
STARTUP_PAUSE_S = 3

logger = logging.getLogger("app.db")


def database_url(settings: Settings) -> URL:
    if settings.database_url:
        return make_url(settings.database_url)
    # URL.create échappe lui-même les caractères spéciaux du mot de passe
    return URL.create(
        "mssql+pymssql",
        username=settings.db_user,
        password=settings.db_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )


def create_db_engine(settings: Settings) -> Engine:
    url = database_url(settings)
    options: dict = {}
    if url.get_backend_name() == "mssql":
        options.update(
            connect_args={"login_timeout": LOGIN_TIMEOUT_S, "timeout": QUERY_TIMEOUT_S},
            pool_size=POOL_SIZE,
            max_overflow=POOL_OVERFLOW,
        )
    elif url.database in (None, "", ":memory:"):
        # SQLite en mémoire (tests) : une seule connexion, sinon chacune aurait sa propre base
        options.update(poolclass=StaticPool, connect_args={"check_same_thread": False})
    return create_engine(
        url,
        # Vérifie la connexion avant usage : la base peut redémarrer sans le Backend
        pool_pre_ping=True,
        # Une erreur SQL ne recopie pas les questions ni les adresses e-mail dans les journaux
        hide_parameters=True,
        # L'arabe et les accents restent lisibles dans SSMS
        json_serializer=lambda value: json.dumps(value, ensure_ascii=False),
        **options,
    )


def create_tables(engine: Engine) -> None:
    """Crée les tables absentes ; ne modifie ni ne supprime celles qui existent."""
    for attempt in range(1, STARTUP_ATTEMPTS + 1):
        try:
            Base.metadata.create_all(engine)
            return
        except OperationalError:
            if attempt == STARTUP_ATTEMPTS:
                raise
            logger.warning("Base de données injoignable au démarrage (essai %d/%d)", attempt, STARTUP_ATTEMPTS)
            time.sleep(STARTUP_PAUSE_S)


def check_database(engine: Engine) -> ServiceHealth:
    """État de la base. Ne lève jamais : une panne est un résultat, pas une erreur."""
    started = time.perf_counter()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except DBAPIError:
        return ServiceHealth(status="down", detail="Base de données injoignable.")
    return ServiceHealth(status="up", latency_ms=round((time.perf_counter() - started) * 1000))
