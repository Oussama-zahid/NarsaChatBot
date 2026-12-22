"""Fixtures communes : une application de test et un faux AI Engine.

Le faux AI Engine est branché via `httpx.MockTransport` : le vrai AIEngineClient est
utilisé (donc testé), seule la couche réseau est remplacée. Aucun port n'est ouvert.

La base est un SQLite en mémoire, neuf à chaque test : mêmes tables et mêmes requêtes SQLAlchemy
que SQL Server, sans serveur à démarrer. SQL Server lui-même est couvert par la CI (job
« Intégration »), qui lance la pile complète.
"""

from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_ai_engine_client
from app.clients.ai_engine_client import AIEngineClient
from app.core import security
from app.core.config import Settings, get_settings
from app.main import create_app

AI_ANSWER = {
    "answer": "Pour obtenir le permis, inscrivez-vous dans une auto-école agréée.",
    "sources": [{"document": "guide_permis.pdf", "excerpt": "Étapes de l'examen…", "score": 0.87}],
    "language": "fr",
    "confidence": 0.82,
    "processing_time_ms": 1240,
}
AI_HEALTH = {"status": "ok", "version": "0.1.0", "index_loaded": True}


def ai_answer_with_trace(request: httpx.Request) -> httpx.Response:
    """Réponse avec trace, comme l'AI Engine v1.3 : il reprend l'X-Request-ID reçu."""
    trace = {
        "request_id": request.headers.get("X-Request-ID"),
        "outcome": "answered",
        "steps": [{"name": "retrieval", "duration_ms": 2.5}],
        "passages": [{"document": "Fiche P1", "section": "Résumé", "score": 0.91, "cited": True}],
        "total_ms": 7.1,
    }
    return httpx.Response(200, json={**AI_ANSWER, "trace": trace})


ADMIN_CODE = "code-admin-de-test"
PASSWORD = "motdepasse-de-test"

Handler = Callable[[httpx.Request], httpx.Response]


class FakeAIEngine:
    """Simule /v1/query et /v1/health ; mémorise les requêtes reçues."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.on_query: Handler = lambda request: httpx.Response(200, json=AI_ANSWER)
        self.on_health: Handler = lambda request: httpx.Response(200, json=AI_HEALTH)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/v1/query":
            return self.on_query(request)
        if request.url.path == "/v1/health":
            return self.on_health(request)
        return httpx.Response(404)

    @property
    def query_count(self) -> int:
        return sum(1 for r in self.requests if r.url.path == "/v1/query")


@pytest.fixture(autouse=True)
def cheap_password_hash(monkeypatch):
    """Hachage volontairement lent en service (≈ 0,1 s) : allégé ici, chaque test crée un compte."""
    monkeypatch.setattr(security, "_SCRYPT_N", 2**4)


@pytest.fixture
def settings() -> Settings:
    # _env_file=None : les tests n'utilisent jamais le backend/.env du développeur
    return Settings(
        _env_file=None,
        cors_origins="http://localhost:5173",
        chat_history_max=10,
        database_url="sqlite://",
        jwt_secret="secret-de-test-assez-long-pour-hs256",
        admin_signup_code=ADMIN_CODE,
    )


@pytest.fixture
def fake_ai() -> FakeAIEngine:
    return FakeAIEngine()


def _build_client(settings: Settings, fake_ai: FakeAIEngine, **kwargs) -> TestClient:
    app = create_app(settings)
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(fake_ai.handle), base_url="http://ai-engine.test")
    ai_client = AIEngineClient(http_client, timeout=settings.ai_engine_timeout, health_timeout=1)
    app.dependency_overrides[get_ai_engine_client] = lambda: ai_client
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app, **kwargs)


def register(client: TestClient, email: str, **fields) -> dict:
    """Crée un compte (citoyen sauf indication contraire) et renvoie son en-tête Authorization."""
    payload = {"full_name": "Sara Alami", "email": email, "password": PASSWORD, **fields}
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def anonymous(settings: Settings, fake_ai: FakeAIEngine):
    """Client sans compte."""
    # « with » déclenche le lifespan (création des tables et des services)
    with _build_client(settings, fake_ai) as test_client:
        yield test_client


@pytest.fixture
def client(anonymous: TestClient) -> TestClient:
    """Client connecté en tant que citoyen."""
    anonymous.headers.update(register(anonymous, "sara@example.ma"))
    return anonymous


@pytest.fixture
def admin_headers(anonymous: TestClient) -> dict:
    return register(anonymous, "admin@example.ma", full_name="Admin NARSA", role="admin", admin_code=ADMIN_CODE)


@pytest.fixture
def client_no_raise(settings: Settings, fake_ai: FakeAIEngine):
    """Comme `client`, mais renvoie la réponse 500 au lieu de relancer l'exception dans le test."""
    with _build_client(settings, fake_ai, raise_server_exceptions=False) as test_client:
        test_client.headers.update(register(test_client, "sara@example.ma"))
        yield test_client
