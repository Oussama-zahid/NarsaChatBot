"""Tests de l'administration : réservée aux administrateurs, statistiques exactes, filtres."""

from datetime import UTC, date, datetime

import httpx
import pytest
from sqlalchemy import update

from app.db.models import ExchangeRow
from tests.conftest import AI_ANSWER, register

OVERVIEW = "/api/admin/overview"
QUESTIONS = "/api/admin/questions"
USERS = "/api/admin/users"


def ask(
    client, fake_ai, headers, question, *, outcome="answered", fiche="Fiche P1 — Permis", language="fr", ms=1000
) -> dict:
    """Pose une question à laquelle le faux AI Engine répond avec cette issue et cette fiche."""
    trace = {"outcome": outcome, "steps": [], "model": "qwen3:8b"}
    sources = [{"document": fiche}, {"document": "Fiche annexe"}] if fiche else []
    answer = {**AI_ANSWER, "sources": sources, "language": language, "processing_time_ms": ms, "trace": trace}
    fake_ai.on_query = lambda request: httpx.Response(200, json=answer)
    response = client.post("/api/chat/message", headers=headers, json={"message": question})
    assert response.status_code == 200, response.text
    return response.json()


def rate(client, headers, exchange, **feedback) -> None:
    url = f"/api/conversations/{exchange['conversation_id']}/messages/{exchange['message']['id']}/feedback"
    assert client.put(url, headers=headers, json=feedback).status_code == 200


@pytest.fixture
def activity(anonymous, fake_ai):
    """Deux citoyens, quatre questions, trois avis."""
    sara = register(anonymous, "sara@example.ma")
    omar = register(anonymous, "omar@example.ma", full_name="Omar Idrissi")
    q1 = ask(anonymous, fake_ai, sara, "Combien coûte le permis ?", ms=1000)
    q2 = ask(anonymous, fake_ai, sara, "كم عقوبة السرعة؟", fiche="Fiche R2 — Vitesse", language="ar", ms=3000)
    q3 = ask(anonymous, fake_ai, omar, "Prix du permis 100% bateau ?", outcome="not_found", fiche=None, ms=2000)
    ask(anonymous, fake_ai, omar, "Bonjour", outcome="small_talk", fiche=None, ms=0)
    rate(anonymous, sara, q1, rating="up")
    rate(anonymous, sara, q2, rating="up")
    rate(anonymous, omar, q3, rating="down", reported=True, comment="Pas de réponse")
    return {"sara": sara, "omar": omar, "questions": [q1, q2, q3]}


@pytest.mark.parametrize("path", [OVERVIEW, QUESTIONS, USERS])
def test_citizens_are_refused(client, path):
    response = client.get(path)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_overview_counts(anonymous, activity, admin_headers):
    data = anonymous.get(OVERVIEW, headers=admin_headers).json()

    assert data["totals"] == {"citizens": 2, "admins": 1, "conversations": 4, "questions": 4}
    assert (data["days"], data["questions"], data["active_users"]) == (30, 4, 2)
    assert data["answer_rate"] == pytest.approx(2 / 3, abs=1e-3)  # la salutation ne compte pas
    assert data["average_response_ms"] == 1500
    assert data["satisfaction"] == {"up": 2, "down": 1, "reported": 1, "rate": pytest.approx(2 / 3, abs=1e-3)}
    assert data["outcomes"][0] == {"name": "answered", "count": 2}
    assert {(s["name"], s["count"]) for s in data["main_sources"]} == {
        ("Fiche P1 — Permis", 1),
        ("Fiche R2 — Vitesse", 1),
    }
    assert data["languages"] == [{"name": "fr", "count": 3}, {"name": "ar", "count": 1}]
    assert len(data["per_day"]) == 30
    assert data["per_day"][-1]["questions"] == 4
    assert data["per_day"][-1]["not_found"] == 1


def test_overview_without_any_activity(anonymous, admin_headers):
    data = anonymous.get(OVERVIEW, headers=admin_headers, params={"days": 7}).json()

    assert data["questions"] == 0
    assert data["answer_rate"] is data["average_response_ms"] is data["satisfaction"]["rate"] is None
    assert [day["questions"] for day in data["per_day"]] == [0] * 7


def test_overview_covers_a_full_year(anonymous, admin_headers):
    data = anonymous.get(OVERVIEW, headers=admin_headers, params={"days": 365}).json()
    days = [date.fromisoformat(entry["day"]) for entry in data["per_day"]]
    assert len(days) == 365
    assert (days[-1] - days[0]).days == 364


def test_days_are_moroccan_days(anonymous, activity):
    """À 23 h 30 UTC, le Maroc est déjà au lendemain (UTC+1), sauf pendant le ramadan (UTC+0)."""
    state = anonymous.app.state
    asked_at = datetime(2026, 3, 9, 23, 30, tzinfo=UTC)
    with state.db_engine.begin() as connection:
        connection.execute(update(ExchangeRow).values(asked_at=asked_at))

    ramadan = state.statistics.overview(2, now=datetime(2026, 3, 10, 12, tzinfo=UTC))
    assert {d.day: d.questions for d in ramadan.per_day} == {date(2026, 3, 9): 4, date(2026, 3, 10): 0}

    with state.db_engine.begin() as connection:
        connection.execute(update(ExchangeRow).values(asked_at=datetime(2026, 4, 9, 23, 30, tzinfo=UTC)))
    april = state.statistics.overview(2, now=datetime(2026, 4, 10, 12, tzinfo=UTC))
    assert {d.day: d.questions for d in april.per_day} == {date(2026, 4, 9): 0, date(2026, 4, 10): 4}


def test_questions_show_the_answer_the_user_and_the_feedback(anonymous, activity, admin_headers):
    data = anonymous.get(QUESTIONS, headers=admin_headers, params={"rating": "down"}).json()

    assert data["total"] == 1
    item = data["questions"][0]
    assert item["question"] == "Prix du permis 100% bateau ?"
    assert item["answer"] == AI_ANSWER["answer"]
    assert (item["outcome"], item["model"], item["response_ms"]) == ("not_found", "qwen3:8b", 2000)
    assert item["user"]["email"] == "omar@example.ma"
    assert item["feedback"] == {"rating": "down", "reported": True, "comment": "Pas de réponse"}
    assert item["sources"] == []
    assert "password" not in str(data)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, ["Bonjour", "Prix du permis 100% bateau ?", "كم عقوبة السرعة؟", "Combien coûte le permis ?"]),
        ({"outcome": "not_found"}, ["Prix du permis 100% bateau ?"]),
        ({"rating": "up"}, ["كم عقوبة السرعة؟", "Combien coûte le permis ?"]),
        ({"reported": True}, ["Prix du permis 100% bateau ?"]),
        ({"reported": False, "rating": "down"}, []),
        ({"search": "السرعة"}, ["كم عقوبة السرعة؟"]),
        ({"search": "omar"}, ["Bonjour", "Prix du permis 100% bateau ?"]),
        ({"search": "0%"}, ["Prix du permis 100% bateau ?"]),  # « % » n'est pas un joker
        ({"search": "%"}, ["Prix du permis 100% bateau ?"]),
        ({"page_size": 1, "page": 2}, ["Prix du permis 100% bateau ?"]),
        ({"page": 9}, []),
    ],
)
def test_question_filters(anonymous, activity, admin_headers, params, expected):
    data = anonymous.get(QUESTIONS, headers=admin_headers, params=params).json()

    assert [item["question"] for item in data["questions"]] == expected


def test_total_ignores_pagination(anonymous, activity, admin_headers):
    data = anonymous.get(QUESTIONS, headers=admin_headers, params={"page_size": 1}).json()
    assert (data["total"], len(data["questions"])) == (4, 1)


def test_users_with_their_number_of_questions(anonymous, activity, admin_headers):
    data = anonymous.get(USERS, headers=admin_headers).json()

    assert data["total"] == 3
    assert {(u["email"], u["role"], u["questions"]) for u in data["users"]} == {
        ("sara@example.ma", "citizen", 2),
        ("omar@example.ma", "citizen", 2),
        ("admin@example.ma", "admin", 0),
    }
    assert all(u["last_login_at"] for u in data["users"])

    found = anonymous.get(USERS, headers=admin_headers, params={"search": "idrissi"}).json()
    assert [u["email"] for u in found["users"]] == ["omar@example.ma"]


@pytest.mark.parametrize(
    ("path", "params"),
    [(OVERVIEW, {"days": 0}), (OVERVIEW, {"days": 366}), (QUESTIONS, {"page": 0}), (QUESTIONS, {"outcome": "autre"})],
)
def test_invalid_parameters(anonymous, admin_headers, path, params):
    assert anonymous.get(path, headers=admin_headers, params=params).status_code == 422


def test_deleted_conversation_leaves_the_statistics(anonymous, activity, admin_headers):
    """Le citoyen efface réellement ses données, avis compris."""
    first = activity["questions"][0]
    url = f"/api/conversations/{first['conversation_id']}"
    assert anonymous.delete(url, headers=activity["sara"]).status_code == 204

    data = anonymous.get(OVERVIEW, headers=admin_headers).json()
    assert (data["totals"]["questions"], data["satisfaction"]["up"]) == (3, 1)
