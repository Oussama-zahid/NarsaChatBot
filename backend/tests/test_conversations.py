"""Tests des routes /api/conversations (barre latérale du Frontend) et des avis sur les réponses."""

import json
import logging

import pytest

from tests.conftest import ai_answer_with_trace

URL = "/api/conversations"


def test_create_and_list(client):
    first = client.post(URL, json={"title": "  Permis  "})
    client.post(URL, json={"title": "Carte grise"})

    assert first.status_code == 201
    assert first.json()["title"] == "Permis"
    assert {"id", "title", "created_at", "updated_at"} <= first.json().keys()

    listed = client.get(URL).json()["conversations"]
    assert [c["title"] for c in listed] == ["Carte grise", "Permis"]  # la plus récente d'abord


def test_create_without_body_or_title(client):
    assert client.post(URL).json()["title"] is None
    assert client.post(URL, json={"title": "   "}).json()["title"] is None


def test_conversation_with_new_message_moves_to_top(client):
    old = client.post(URL, json={"title": "Ancienne"}).json()
    client.post(URL, json={"title": "Récente"})

    client.post("/api/chat/message", json={"conversation_id": old["id"], "message": "Q"})

    assert client.get(URL).json()["conversations"][0]["id"] == old["id"]


def test_messages_of_new_conversation_are_empty(client):
    conv = client.post(URL, json={}).json()

    response = client.get(f"{URL}/{conv['id']}/messages")

    assert response.status_code == 200
    assert response.json() == {"messages": []}


def test_delete(client):
    conv = client.post(URL, json={"title": "À supprimer"}).json()

    assert client.delete(f"{URL}/{conv['id']}").status_code == 204
    assert client.get(URL).json()["conversations"] == []
    assert client.get(f"{URL}/{conv['id']}/messages").status_code == 404


def test_unknown_conversation_returns_404(client):
    for response in (client.get(f"{URL}/inconnue/messages"), client.delete(f"{URL}/inconnue")):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


def test_title_too_long_returns_422(client):
    response = client.post(URL, json={"title": "x" * 201})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# --------------------------------------------------------------------------- avis (👍 / 👎, signalement)


def answered_conversation(client) -> tuple[str, list[dict]]:
    """Conversation avec une question et sa réponse ; renvoie (id, messages)."""
    conversation_id = client.post("/api/chat/message", json={"message": "Q"}).json()["conversation_id"]
    return conversation_id, client.get(f"{URL}/{conversation_id}/messages").json()["messages"]


def feedback_url(conversation_id: str, message_id: str) -> str:
    return f"{URL}/{conversation_id}/messages/{message_id}/feedback"


def test_feedback_is_stored_on_the_answer_and_replaced(client):
    conversation_id, (_, answer) = answered_conversation(client)

    first = client.put(feedback_url(conversation_id, answer["id"]), json={"rating": "up"})
    assert first.status_code == 200
    assert first.json()["feedback"] == {"rating": "up", "reported": False, "comment": None}

    # Le nouvel avis remplace le précédent (le commentaire est nettoyé)
    report = {"rating": None, "reported": True, "comment": "  Le montant indiqué est faux.  "}
    second = client.put(feedback_url(conversation_id, answer["id"]), json=report)
    assert second.json()["feedback"] == {"rating": None, "reported": True, "comment": "Le montant indiqué est faux."}

    stored = client.get(f"{URL}/{conversation_id}/messages").json()["messages"]
    assert [m["feedback"] for m in stored] == [None, second.json()["feedback"]]


def test_feedback_on_a_user_message_is_refused(client):
    conversation_id, (question, _) = answered_conversation(client)

    response = client.put(feedback_url(conversation_id, question["id"]), json={"rating": "down"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "FEEDBACK_NOT_ALLOWED"


def test_feedback_on_unknown_message_or_conversation_returns_404(client):
    conversation_id, _ = answered_conversation(client)

    unknown_message = client.put(feedback_url(conversation_id, "msg_inconnu"), json={"rating": "up"})
    unknown_conversation = client.put(feedback_url("inconnue", "msg_inconnu"), json={"rating": "up"})

    assert unknown_message.status_code == 404
    assert unknown_message.json()["error"]["code"] == "MESSAGE_NOT_FOUND"
    assert unknown_conversation.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


@pytest.mark.parametrize(
    "payload",
    [{"rating": "peut-être"}, {"reported": "pas un booléen"}, {"comment": "x" * 1001}],
    ids=["note-invalide", "signalement-invalide", "commentaire-trop-long"],
)
def test_invalid_feedback_returns_422(client, payload):
    conversation_id, (_, answer) = answered_conversation(client)

    response = client.put(feedback_url(conversation_id, answer["id"]), json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# Saut de ligne, séparateur de ligne Unicode et début de séquence de contrôle du terminal
FORGED_COMMENT = 'Hors sujet\n{"event": "feedback"}\u2028\x9b2J'


def test_feedback_is_logged_with_the_request_id_of_the_answer(client, fake_ai, caplog):
    fake_ai.on_query = ai_answer_with_trace
    data = client.post("/api/chat/message", json={"message": "Q"}, headers={"X-Request-ID": "rid-question"}).json()

    with caplog.at_level(logging.INFO, logger="app.controllers.conversation_controller"):
        client.put(
            feedback_url(data["conversation_id"], data["message"]["id"]),
            json={"rating": "down", "reported": True, "comment": FORGED_COMMENT},
            headers={"X-Request-ID": "rid-avis"},
        )

    (record,) = [r for r in caplog.records if r.name == "app.controllers.conversation_controller"]
    # Une seule ligne, sans caractère de contrôle, quel que soit le commentaire
    assert record.getMessage().isascii() and record.getMessage().isprintable()
    assert json.loads(record.getMessage()) == {
        "event": "feedback",
        "request_id": "rid-avis",
        "message_id": data["message"]["id"],
        "answer_request_id": "rid-question",
        "rating": "down",
        "reported": True,
        "comment": FORGED_COMMENT,
    }
