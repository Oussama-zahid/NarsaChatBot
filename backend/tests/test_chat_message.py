"""Tests de POST /api/chat/message : cas normaux, validation, erreurs de l'AI Engine."""

import json
import logging

import httpx
import pytest

from tests.conftest import ai_answer_with_trace

URL = "/api/chat/message"


def ai_body(fake_ai) -> dict:
    """Corps JSON de la dernière requête reçue par le faux AI Engine."""
    return json.loads(fake_ai.requests[-1].content)


def assert_error(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"]
    return error


# --------------------------------------------------------------------------- cas normaux


def test_success_without_conversation_creates_one(client, fake_ai):
    response = client.post(URL, json={"message": "  Comment obtenir le permis ?  "})

    assert response.status_code == 200
    data = response.json()
    assert data["message"]["role"] == "assistant"
    assert data["message"]["content"].startswith("Pour obtenir le permis")
    assert data["message"]["sources"] == [
        {"title": "guide_permis.pdf", "url": None, "excerpt": "Étapes de l'examen…", "score": 0.87}
    ]
    assert data["user_message"] == {**data["user_message"], "role": "user", "content": "Comment obtenir le permis ?"}
    assert data["conversation"]["id"] == data["conversation_id"]
    assert data["conversation"]["title"] == "Comment obtenir le permis ?"
    assert data["metadata"] == {
        "language": "fr",
        "confidence": 0.82,
        "processing_time_ms": 1240,
        "request_id": response.headers["X-Request-ID"],
    }
    assert data["message"]["trace"] is None  # l'AI Engine de ce test n'en renvoie pas
    assert data["message"]["feedback"] is None

    # La conversation créée apparaît dans la liste, avec ses deux messages
    assert [c["id"] for c in client.get("/api/conversations").json()["conversations"]] == [data["conversation_id"]]
    messages = client.get(f"/api/conversations/{data['conversation_id']}/messages").json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]


def test_request_is_translated_to_ai_contract(client, fake_ai):
    conv = client.post("/api/conversations", json={"title": "Permis"}).json()
    history = [{"role": "user", "content": "Bonjour"}, {"role": "assistant", "content": "Bonjour !"}]

    client.post(URL, json={"conversation_id": conv["id"], "message": "Et le code ?", "history": history})

    assert fake_ai.requests[-1].method == "POST"
    assert ai_body(fake_ai) == {
        "question": "Et le code ?",
        "session_id": conv["id"],
        "language": "auto",
        "history": history,
    }


def test_request_id_is_forwarded_to_ai_engine_and_returned(client, fake_ai):
    response = client.post(URL, json={"message": "Q"}, headers={"X-Request-ID": "front-123"})

    assert fake_ai.requests[-1].headers["X-Request-ID"] == "front-123"
    assert response.headers["X-Request-ID"] == "front-123"
    assert response.json()["metadata"]["request_id"] == "front-123"


@pytest.mark.parametrize("received", [None, "", "pas valide !", "x" * 65])
def test_request_id_is_created_when_missing_or_invalid(client, fake_ai, received):
    headers = {"X-Request-ID": received} if received is not None else {}

    response = client.post(URL, json={"message": "Q"}, headers=headers)

    created = response.headers["X-Request-ID"]
    assert len(created) == 32 and created != received
    assert fake_ai.requests[-1].headers["X-Request-ID"] == created


def test_trace_is_relayed_and_kept_in_history(client, fake_ai):
    fake_ai.on_query = ai_answer_with_trace

    data = client.post(URL, json={"message": "Q"}, headers={"X-Request-ID": "rid-1"}).json()

    trace = data["message"]["trace"]
    assert trace["request_id"] == "rid-1"  # même identifiant de bout en bout
    assert trace["passages"][0] == {"document": "Fiche P1", "section": "Résumé", "score": 0.91, "cited": True}
    messages = client.get(f"/api/conversations/{data['conversation_id']}/messages").json()["messages"]
    assert [m["trace"] for m in messages] == [None, trace]


def test_each_request_is_logged_as_one_json_line(client, caplog):
    with caplog.at_level(logging.INFO, logger="app.requests"):
        client.post(URL, json={"message": "Q"}, headers={"X-Request-ID": "rid-log"})

    lines = [json.loads(r.getMessage()) for r in caplog.records if r.name == "app.requests"]
    assert len(lines) == 1
    line = lines[0]
    assert line | {"duration_ms": 0} == {
        "event": "http_request",
        "request_id": "rid-log",
        "method": "POST",
        "path": URL,
        "status": 200,
        "duration_ms": 0,
    }
    assert line["duration_ms"] >= 0


def test_history_is_truncated_to_chat_history_max(client, fake_ai):
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(15)]

    client.post(URL, json={"message": "Q", "history": history})

    sent = ai_body(fake_ai)["history"]
    assert len(sent) == 10
    assert sent[-1]["content"] == "m14"  # on garde les plus récents


def test_existing_conversation_keeps_its_title(client):
    conv = client.post("/api/conversations", json={"title": "Mon titre"}).json()

    data = client.post(URL, json={"conversation_id": conv["id"], "message": "Q"}).json()

    assert data["conversation_id"] == conv["id"]
    assert data["conversation"]["title"] == "Mon titre"


def test_frontend_payload_format_is_accepted(client):
    """Corps exact produit par frontend/src/services/http/mappers.js (toSendMessagePayload)."""
    conv = client.post("/api/conversations", json={"title": "Carte grise"}).json()
    payload = {"conversation_id": conv["id"], "message": "Quels documents ?", "history": []}

    assert client.post(URL, json=payload).status_code == 200


# --------------------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "payload",
    [
        {"message": ""},
        {"message": "   \n\t "},
        {},
        {"message": None},
        {"message": 123},
        {"message": "x" * 2001},
        {"message": "Q", "history": [{"role": "system", "content": "x"}]},
        {"message": "Q", "history": [{"role": "user", "content": ""}]},
        {"message": "Q", "history": "pas une liste"},
    ],
    ids=["vide", "espaces", "absent", "null", "nombre", "trop-long", "role-invalide", "contenu-vide", "history-type"],
)
def test_invalid_payload_returns_422_without_calling_ai(client, fake_ai, payload):
    response = client.post(URL, json=payload)

    error = assert_error(response, 422, "VALIDATION_ERROR")
    assert error["details"]
    assert fake_ai.query_count == 0


def test_malformed_json_returns_422(client, fake_ai):
    response = client.post(URL, content="{pas du json", headers={"Content-Type": "application/json"})

    assert_error(response, 422, "VALIDATION_ERROR")
    assert fake_ai.query_count == 0


def test_non_utf8_body_returns_400_with_generic_message(client, fake_ai):
    body = '{"message": "pas prêt"}'.encode("latin-1")  # « ê » non encodé en UTF-8

    response = client.post(URL, content=body, headers={"Content-Type": "application/json"})

    assert_error(response, 400, "INVALID_REQUEST")
    assert "parsing" not in response.text  # pas de message technique du framework
    assert fake_ai.query_count == 0


def test_max_length_message_is_accepted(client):
    assert client.post(URL, json={"message": "x" * 2000}).status_code == 200


def test_unknown_conversation_returns_404_without_calling_ai(client, fake_ai):
    response = client.post(URL, json={"conversation_id": "conv_inconnue", "message": "Q"})

    assert_error(response, 404, "CONVERSATION_NOT_FOUND")
    assert fake_ai.query_count == 0


# --------------------------------------------------------------------------- erreurs AI Engine


def raise_(exc_type):
    def handler(request):
        raise exc_type("simulé", request=request)

    return handler


def ai_error(status: int, code: str):
    """Réponse d'erreur au format du contrat AI."""
    return lambda request: httpx.Response(status, json={"error": {"code": code, "message": "x"}})


@pytest.mark.parametrize(
    ("on_query", "status", "code"),
    [
        (raise_(httpx.ConnectError), 503, "AI_ENGINE_UNAVAILABLE"),
        (raise_(httpx.RemoteProtocolError), 503, "AI_ENGINE_UNAVAILABLE"),
        (raise_(httpx.ReadTimeout), 504, "AI_ENGINE_TIMEOUT"),
        (raise_(httpx.ConnectTimeout), 504, "AI_ENGINE_TIMEOUT"),
        (ai_error(503, "NOT_READY"), 503, "AI_ENGINE_UNAVAILABLE"),
        (ai_error(500, "INTERNAL_ERROR"), 502, "AI_ENGINE_ERROR"),
        (ai_error(400, "INVALID_REQUEST"), 502, "AI_ENGINE_ERROR"),
        (lambda r: httpx.Response(200, text="<html>pas du json</html>"), 502, "AI_ENGINE_INVALID_RESPONSE"),
        (lambda r: httpx.Response(200, json={"sources": []}), 502, "AI_ENGINE_INVALID_RESPONSE"),
        (lambda r: httpx.Response(200, json={"answer": "   "}), 502, "AI_ENGINE_INVALID_RESPONSE"),
        (
            lambda r: httpx.Response(200, json={"answer": "ok", "sources": [{"excerpt": "sans document"}]}),
            502,
            "AI_ENGINE_INVALID_RESPONSE",
        ),
        (lambda r: httpx.Response(200, json=["liste"]), 502, "AI_ENGINE_INVALID_RESPONSE"),
    ],
    ids=[
        "injoignable",
        "connexion-coupee",
        "timeout-lecture",
        "timeout-connexion",
        "ai-503",
        "ai-500",
        "ai-400",
        "json-illisible",
        "answer-absent",
        "answer-vide",
        "source-invalide",
        "json-non-objet",
    ],
)
def test_ai_engine_failures_are_translated(client, fake_ai, on_query, status, code):
    fake_ai.on_query = on_query

    response = client.post(URL, json={"message": "Q"})

    error = assert_error(response, status, code)
    # Aucun détail technique exposé au navigateur
    assert "ai-engine.test" not in response.text
    assert "simulé" not in error["message"]


def test_failed_reply_stores_nothing(client, fake_ai):
    conv = client.post("/api/conversations", json={"title": "T"}).json()
    fake_ai.on_query = raise_(httpx.ConnectError)

    client.post(URL, json={"conversation_id": conv["id"], "message": "Q"})
    client.post(URL, json={"message": "sans conversation"})

    # Ni message orphelin, ni conversation vide créée
    assert client.get(f"/api/conversations/{conv['id']}/messages").json()["messages"] == []
    assert len(client.get("/api/conversations").json()["conversations"]) == 1


def test_unexpected_error_returns_generic_500(client_no_raise, fake_ai):
    def boom(request):
        raise RuntimeError("secret interne")

    fake_ai.on_query = boom

    response = client_no_raise.post(URL, json={"message": "Q"})

    assert_error(response, 500, "INTERNAL_ERROR")
    assert "secret interne" not in response.text


# --------------------------------------------------------------------------- HTTP / CORS


def test_unknown_route_uses_common_error_format(client):
    assert_error(client.get("/api/inexistant"), 404, "NOT_FOUND")


def test_wrong_method_uses_common_error_format(client):
    assert_error(client.get(URL), 405, "METHOD_NOT_ALLOWED")


def test_cors_preflight_allows_frontend_origin(client):
    response = client.options(
        URL,
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_allows_feedback_and_request_id(client):
    response = client.options(
        "/api/conversations/c/messages/m/feedback",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type,x-request-id",
        },
    )

    assert response.status_code == 200
    assert "PUT" in response.headers["access-control-allow-methods"]


def test_cors_rejects_unknown_origin(client):
    response = client.options(
        URL, headers={"Origin": "http://malveillant.example", "Access-Control-Request-Method": "POST"}
    )

    assert "access-control-allow-origin" not in response.headers
