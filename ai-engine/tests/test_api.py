"""Endpoints du contrat (docs/API_CONTRACT.md) : formats de réponse et codes d'erreur."""

from fastapi.testclient import TestClient

from config import APP_VERSION
from main import create_app
from rag.engine import RagEngine
from tests.conftest import FakeGenerator


def test_health_is_ok_when_the_index_is_loaded(client: TestClient):
    response = client.get("/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": APP_VERSION,
        "index_loaded": True,
        "answer_mode": "extractive",
    }


def test_health_reports_the_generative_mode(engine: RagEngine):
    generative = RagEngine(engine.index, engine.embedder, engine.min_score, FakeGenerator(None))

    with TestClient(create_app(lambda: generative)) as client:
        assert client.get("/v1/health").json()["answer_mode"] == "generative"


def test_query_returns_the_contract_format(client: TestClient):
    response = client.post(
        "/v1/query",
        json={
            "question": "Combien coûte la visite technique ?",
            "session_id": "abc",
            "language": "auto",
            "history": [{"role": "user", "content": "Bonjour"}, {"role": "assistant", "content": "Bonjour !"}],
            "options": {"top_k": 2},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"answer", "sources", "language", "confidence", "processing_time_ms"}
    assert 1 <= len(body["sources"]) <= 2
    first = body["sources"][0]
    assert first["document"] == "Fiche T1 — Visite technique des voitures"
    assert first["excerpt"] and 0 <= first["score"] <= 1
    assert first["url"].startswith("https://example.org/")
    assert body["language"] == "fr"
    assert isinstance(body["processing_time_ms"], int)


def test_unknown_topic_returns_200_with_no_source(client: TestClient):
    body = client.post("/v1/query", json={"question": "Recette du couscous aux légumes"}).json()

    assert body["sources"] == []
    assert body["answer"]
    assert body["confidence"] < 0.3


def test_greeting_returns_a_presentation_with_null_confidence(client: TestClient):
    body = client.post("/v1/query", json={"question": "Merci beaucoup"}).json()

    assert body["sources"] == []
    assert "assistant NARSA" in body["answer"]
    assert body["confidence"] is None


def test_short_follow_up_uses_the_previous_user_question(client: TestClient):
    history = [{"role": "user", "content": "Combien coûte la visite technique ?"}]
    body = client.post("/v1/query", json={"question": "Et ensuite ?", "history": history}).json()

    assert body["sources"][0]["document"].startswith("Fiche T1")


def test_missing_question_is_an_invalid_request(client: TestClient):
    response = client.post("/v1/query", json={"session_id": "abc"})

    assert response.status_code == 400
    assert response.json() == {"error": {"code": "INVALID_REQUEST", "message": "Le champ 'question' est obligatoire."}}


def test_malformed_json_is_an_invalid_request(client: TestClient):
    response = client.post("/v1/query", content="{pas du json", headers={"Content-Type": "application/json"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_out_of_range_values_are_validation_errors(client: TestClient):
    for payload in (
        {"question": "   "},
        {"question": "x" * 2001},
        {"question": "Visite technique ?", "options": {"top_k": 21}},
        {"question": "Visite technique ?", "language": "es"},
    ):
        response = client.post("/v1/query", json=payload)
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_engine_failure_at_startup_gives_degraded_health_and_503():
    def broken_factory() -> RagEngine:
        raise RuntimeError("modèle introuvable")

    with TestClient(create_app(broken_factory)) as client:
        assert client.get("/v1/health").json() == {
            "status": "degraded",
            "version": APP_VERSION,
            "index_loaded": False,
            "answer_mode": "extractive",
        }
        response = client.post("/v1/query", json={"question": "Visite technique ?"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "NOT_READY"


def test_unexpected_error_returns_500_without_details(engine: RagEngine, monkeypatch):
    def crash(*_args, **_kwargs):
        raise RuntimeError("détail interne à ne pas exposer")

    monkeypatch.setattr(engine, "answer", crash)
    with TestClient(create_app(lambda: engine), raise_server_exceptions=False) as client:
        response = client.post("/v1/query", json={"question": "Visite technique ?"})

    assert response.status_code == 500
    assert response.json() == {"error": {"code": "INTERNAL_ERROR", "message": "Erreur interne de l'AI Engine."}}
