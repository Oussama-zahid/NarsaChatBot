"""Endpoints du contrat (docs/API_CONTRACT.md) : formats de réponse et codes d'erreur."""

import json
import threading

from fastapi.testclient import TestClient

from config import APP_VERSION
from main import create_app
from rag.engine import RagEngine
from rag.generator import GeneratedAnswer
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


class WarmingGenerator(FakeGenerator):
    """Modèle local simulé : enregistre son chargement au démarrage du service."""

    def __init__(self) -> None:
        super().__init__(None)
        self.loaded = threading.Event()

    def warm_up(self) -> None:
        self.loaded.set()


def test_local_model_is_loaded_at_startup(engine: RagEngine):
    generator = WarmingGenerator()
    generative = RagEngine(engine.index, engine.embedder, engine.min_score, generator)

    with TestClient(create_app(lambda: generative)):
        assert generator.loaded.wait(timeout=5)


class NamedGenerator(FakeGenerator):
    model = "qwen3:8b"


def test_trace_names_the_model_that_wrote_the_answer(engine: RagEngine):
    generator = NamedGenerator(GeneratedAnswer(answered=True, answer="La visite coûte 300 DH.", used_documents=[]))
    generative = RagEngine(engine.index, engine.embedder, engine.min_score, generator)

    with TestClient(create_app(lambda: generative)) as client:
        trace = client.post("/v1/query", json={"question": "Combien coûte la visite technique ?"}).json()["trace"]

    assert (trace["answer_mode"], trace["model"]) == ("generative", "qwen3:8b")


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
    assert set(body) == {"answer", "sources", "language", "confidence", "processing_time_ms", "trace"}
    assert 1 <= len(body["sources"]) <= 2
    first = body["sources"][0]
    assert first["document"] == "Fiche T1 — Visite technique des voitures"
    assert first["excerpt"] and 0 <= first["score"] <= 1
    assert first["url"].startswith("https://example.org/")
    assert body["language"] == "fr"
    assert isinstance(body["processing_time_ms"], int)


def test_query_returns_the_real_trace_and_the_request_id(client: TestClient):
    response = client.post(
        "/v1/query", json={"question": "Combien coûte la visite technique ?"}, headers={"X-Request-ID": "req-42"}
    )

    trace = response.json()["trace"]
    assert response.headers["X-Request-ID"] == "req-42" == trace["request_id"]
    assert [step["name"] for step in trace["steps"]] == [
        "analysis",
        "embedding",
        "retrieval",
        "validation",
        "selection",
        "generation",
    ]
    assert trace["outcome"] == "answered" and trace["search_query"] == "Combien coûte la visite technique ?"
    assert any(passage["cited"] for passage in trace["passages"])
    assert all(0 <= passage["score"] <= 1 for passage in trace["passages"])


def test_request_id_is_created_when_missing_or_invalid(client: TestClient):
    created = client.post("/v1/query", json={"question": "Bonjour"})
    replaced = client.post("/v1/query", json={"question": "Bonjour"}, headers={"X-Request-ID": "<script>"})

    assert len(created.headers["X-Request-ID"]) == 32
    assert replaced.headers["X-Request-ID"] != "<script>"
    # Une salutation n'est pas cherchée : la trace n'a que l'analyse
    assert [step["name"] for step in created.json()["trace"]["steps"]] == ["analysis"]


def test_each_query_is_logged_as_one_json_line(client: TestClient, caplog):
    with caplog.at_level("INFO", logger="ai_engine"):
        client.post(
            "/v1/query", json={"question": "Combien coûte la visite technique ?"}, headers={"X-Request-ID": "r1"}
        )

    records = [json.loads(record.message) for record in caplog.records if record.message.startswith("{")]
    assert records[-1]["request_id"] == "r1"
    assert records[-1]["outcome"] == "answered"
    assert set(records[-1]["steps_ms"]) == {
        "analysis",
        "embedding",
        "retrieval",
        "validation",
        "selection",
        "generation",
    }
    assert records[-1]["cache"] == "none"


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
