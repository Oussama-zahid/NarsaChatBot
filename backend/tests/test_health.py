"""Tests de GET /api/chat/health : le Backend répond toujours 200 et détaille chaque service."""

import httpx
import pytest

URL = "/api/chat/health"


def test_all_services_up(client, fake_ai):
    response = client.get(URL)

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["services"]["backend"] == {"status": "up", "version": "0.1.0", "detail": None, "latency_ms": None}
    ai = data["services"]["ai_engine"]
    assert ai["status"] == "up"
    assert ai["version"] == "0.1.0"
    assert isinstance(ai["latency_ms"], int)
    assert fake_ai.requests[-1].url.path == "/v1/health"


@pytest.mark.parametrize(
    ("ai_health", "detail"),
    [
        ({"status": "degraded", "version": "0.1.0", "index_loaded": True}, "Service dégradé."),
        ({"status": "ok", "version": "0.1.0", "index_loaded": False}, "Index de recherche non chargé."),
    ],
)
def test_ai_engine_degraded(client, fake_ai, ai_health, detail):
    fake_ai.on_health = lambda request: httpx.Response(200, json=ai_health)

    data = client.get(URL).json()

    assert data["status"] == "degraded"
    assert data["services"]["ai_engine"]["status"] == "degraded"
    assert data["services"]["ai_engine"]["detail"] == detail


def _raise(exc_type):
    def handler(request):
        raise exc_type("simulé", request=request)

    return handler


@pytest.mark.parametrize(
    "on_health",
    [
        _raise(httpx.ConnectError),
        _raise(httpx.ReadTimeout),
        lambda r: httpx.Response(503, json={"error": {"code": "NOT_READY", "message": "x"}}),
        lambda r: httpx.Response(500),
        lambda r: httpx.Response(200, text="pas du json"),
        lambda r: httpx.Response(200, json={"status": "inconnu"}),
    ],
    ids=["injoignable", "timeout", "ai-503", "ai-500", "json-illisible", "statut-invalide"],
)
def test_ai_engine_down_still_returns_200(client, fake_ai, on_health):
    fake_ai.on_health = on_health

    response = client.get(URL)

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "degraded"
    assert data["services"]["backend"]["status"] == "up"
    ai = data["services"]["ai_engine"]
    assert ai["status"] == "down"
    assert ai["detail"]
    assert "ai-engine.test" not in response.text
