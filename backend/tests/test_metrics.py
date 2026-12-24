"""Tests de GET /api/metrics : ce que Prometheus lit, et ce qui ne doit jamais y figurer."""

import httpx
import pytest

from app.core.config import APP_VERSION
from tests.conftest import AI_ANSWER, _build_client, ai_answer_with_trace

METRICS_URL = "/api/metrics"
CHAT_URL = "/api/chat/message"


def ask(client, question="Comment obtenir le permis ?"):
    return client.post(CHAT_URL, json={"message": question})


def samples(client, name: str) -> list[str]:
    """Les lignes de la page qui donnent une valeur à cette métrique."""
    return [line for line in client.get(METRICS_URL).text.splitlines() if line.startswith(name)]


def test_metrics_are_public_and_readable_by_prometheus(anonymous):
    response = anonymous.get(METRICS_URL)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/plain")
    assert "# TYPE narsa_questions_total counter" in response.text


def test_metrics_give_the_deployed_revision(fake_ai, settings):
    deployed = settings.model_copy(update={"app_revision": "abc123"})
    with _build_client(deployed, fake_ai) as client:
        assert samples(client, "narsa_build_info") == [
            f'narsa_build_info{{revision="abc123",version="{APP_VERSION}"}} 1.0'
        ]


def test_answered_question_is_counted(client, fake_ai):
    fake_ai.on_query = ai_answer_with_trace

    ask(client)
    ask(client)

    # La trace du faux AI Engine ne précise pas le mode de réponse
    expected = 'narsa_questions_total{answer_mode="unknown",language="fr",outcome="answered"} 2.0'
    assert samples(client, "narsa_questions_total") == [expected]


@pytest.mark.parametrize(
    ("answer", "labels"),
    [
        (
            {"language": "ar", "trace": {"outcome": "off_topic", "answer_mode": "extractive"}},
            'answer_mode="extractive",language="ar",outcome="off_topic"',
        ),
        ({"trace": None}, 'answer_mode="unknown",language="fr",outcome="unknown"'),
        # Valeurs inattendues : regroupées, elles ne créent pas de nouvelle série
        (
            {"language": "xx", "trace": {"outcome": "nouveau", "answer_mode": ["x"]}},
            'answer_mode="unknown",language="unknown",outcome="unknown"',
        ),
    ],
    ids=["hors-sujet", "sans-trace", "valeurs-inconnues"],
)
def test_question_labels(client, fake_ai, answer, labels):
    fake_ai.on_query = lambda request: httpx.Response(200, json={**AI_ANSWER, **answer})

    ask(client)

    assert samples(client, "narsa_questions_total") == [f"narsa_questions_total{{{labels}}} 1.0"]


def test_failed_question_is_an_http_error_not_a_question(client, fake_ai):
    fake_ai.on_query = lambda request: httpx.Response(500)

    assert ask(client).status_code == 502

    assert samples(client, "narsa_questions_total") == []
    assert samples(client, 'http_requests_total{handler="/api/chat/message"') == [
        'http_requests_total{handler="/api/chat/message",method="POST",status="5xx"} 1.0'
    ]


def test_duration_has_a_bound_at_the_performance_threshold(client):
    ask(client)

    assert samples(
        client, 'http_request_duration_seconds_bucket{handler="/api/chat/message",le="0.5",method="POST"}'
    ) == ['http_request_duration_seconds_bucket{handler="/api/chat/message",le="0.5",method="POST"} 1.0']


def test_metrics_page_neither_counts_itself_nor_reveals_users(client):
    ask(client, "Ma question très personnelle")
    client.get(METRICS_URL)

    page = client.get(METRICS_URL).text

    assert f'handler="{METRICS_URL}"' not in page
    assert "personnelle" not in page
    assert "sara@example.ma" not in page
