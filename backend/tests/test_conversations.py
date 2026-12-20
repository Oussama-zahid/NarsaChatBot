"""Tests des routes /api/conversations, utilisées par la barre latérale du Frontend."""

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
