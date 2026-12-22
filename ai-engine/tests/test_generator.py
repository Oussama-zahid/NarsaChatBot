"""Rédaction par Claude ou par un modèle local (Ollama), testée sans réseau et sans vraie clé.

- Un faux client vérifie la requête construite et le traitement de chaque réponse possible.
- Le vrai SDK, branché sur un transport HTTP simulé, vérifie qu'il accepte ces paramètres et
  sait lire la réponse structurée.
- Un faux `urlopen` remplace le serveur Ollama.

Aucun de ces tests ne prouve que l'API réelle répond comme prévu : cela demande une clé et des
crédits. Le modèle local est mesuré sur les jeux d'évaluation (evaluation/README.md).
"""

import io
import json
import urllib.error
from dataclasses import replace
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import ValidationError

from config import Settings
from nlp.chunking import Passage
from rag.answer import RetrievedPassage
from rag.generator import (
    FALLBACK_BETA,
    LOCAL_SYSTEM_PROMPT,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_OPTIONS,
    SYSTEM_PROMPT,
    ClaudeGenerator,
    GeneratedAnswer,
    OllamaGenerator,
    build_user_message,
    check_generated,
    create_generator,
    numbers_in,
)


class FakeMessages:
    """Remplace `client.beta.messages` : enregistre chaque requête, renvoie une réponse fixée."""

    def __init__(self, response: object = None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.requests: list[dict] = []

    def parse(self, **request: object) -> object:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return self.response


def fake_client(response: object = None, error: Exception | None = None) -> SimpleNamespace:
    return SimpleNamespace(beta=SimpleNamespace(messages=FakeMessages(response, error)))


def claude_response(parsed: GeneratedAnswer | None, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(stop_reason=stop_reason, parsed_output=parsed)


def passage(document_id: str, text: str) -> RetrievedPassage:
    return RetrievedPassage(
        Passage(
            id=f"{document_id}-1",
            position=1,
            document_id=document_id,
            document_label=f"Fiche {document_id} — Tarifs",
            titre="Tarifs",
            section="Frais",
            text=text,
            url=None,
        ),
        0.9,
    )


PASSAGES = [passage("C5", "La visite coûte 300 DH. **[Secondaire]**")]
ANSWER = GeneratedAnswer(answered=True, answer="La visite coûte 300 DH [C5].", used_documents=["C5"])


def test_request_follows_the_configuration_and_asks_for_a_structured_answer():
    client = fake_client(claude_response(ANSWER))
    generator = ClaudeGenerator(client, "claude-opus-5-5", "low", 4096)

    assert generator.generate("Combien coûte la visite ?", PASSAGES, "fr") == ANSWER

    request = client.beta.messages.requests[0]
    assert request["model"] == "claude-opus-5-5"
    assert request["max_tokens"] == 4096
    assert request["output_config"] == {"effort": "low"}
    assert request["output_format"] is GeneratedAnswer
    assert request["system"] == SYSTEM_PROMPT
    # Repli côté serveur si le modèle décline la requête
    assert request["betas"] == [FALLBACK_BETA]
    assert request["fallbacks"] == "default"
    assert request["messages"] == [
        {"role": "user", "content": build_user_message("Combien coûte la visite ?", PASSAGES, "fr")}
    ]


def test_user_message_carries_passages_question_and_language():
    message = build_user_message("Et pour une moto ?", PASSAGES, "ar", "Combien coûte la visite ?")

    assert '<passage fiche="C5" titre="Fiche C5 — Tarifs" section="Frais">' in message
    assert "La visite coûte 300 DH. **[Secondaire]**" in message
    assert "Question précédente de l'usager : Combien coûte la visite ?" in message
    assert message.endswith("Question : Et pour une moto ?\nLangue de la réponse : arabe")


def test_user_message_gives_each_passage_its_link_and_whether_it_is_official():
    official = RetrievedPassage(replace(PASSAGES[0].passage, url="https://khadamatnarsa.ma/fr/x"), 0.9)
    press = RetrievedPassage(replace(PASSAGES[0].passage, url="https://presse.ma/a"), 0.8)

    message = build_user_message("Combien coûte la visite ?", [official, press], "fr")

    assert 'section="Frais" lien="https://khadamatnarsa.ma/fr/x" officiel="oui">' in message
    assert 'lien="https://presse.ma/a" officiel="non">' in message
    assert "Question précédente" not in build_user_message("Combien coûte la visite ?", PASSAGES, "fr")


@pytest.mark.parametrize(
    "response",
    [
        claude_response(None, stop_reason="refusal"),  # le modèle et son repli ont décliné
        claude_response(ANSWER, stop_reason="max_tokens"),  # sortie tronquée
        claude_response(None),  # sortie absente
    ],
)
def test_unusable_response_gives_none(response: SimpleNamespace):
    generator = ClaudeGenerator(fake_client(response), "claude-opus-5-5", "low", 4096)

    assert generator.generate("Combien coûte la visite ?", PASSAGES, "fr") is None


@pytest.mark.parametrize(
    "error",
    [
        anthropic.AnthropicError("crédit insuffisant"),  # erreur de l'API ou du réseau
        ValueError("JSON invalide"),  # sortie qui ne respecte pas le format
    ],
)
def test_failed_call_gives_none(error: Exception):
    generator = ClaudeGenerator(fake_client(error=error), "claude-opus-5-5", "low", 4096)

    assert generator.generate("Combien coûte la visite ?", PASSAGES, "fr") is None


def test_no_key_means_no_generator():
    assert create_generator(Settings(_env_file=None, llm_api_key=None, ollama_url=None)) is None
    # Lignes « LLM_API_KEY= » et « OLLAMA_URL= » de .env.example laissées vides
    assert create_generator(Settings(_env_file=None, llm_api_key="", ollama_url="")) is None


def test_generator_uses_the_configured_key_and_settings():
    settings = Settings(
        _env_file=None, llm_api_key="sk-ant-test", llm_model="claude-opus-5-5", llm_effort="medium", llm_timeout=12
    )

    generator = create_generator(settings)

    assert generator is not None
    assert generator.client.api_key == "sk-ant-test"
    assert generator.client.timeout == 12
    assert generator.client.max_retries == 0
    assert (generator.model, generator.effort) == ("claude-opus-5-5", "medium")


def test_key_never_appears_in_the_settings_display():
    settings = Settings(_env_file=None, llm_api_key="sk-ant-secret")

    assert "sk-ant-secret" not in repr(settings)
    assert settings.llm_api_key.get_secret_value() == "sk-ant-secret"


# --- Vrai SDK, réponses HTTP simulées ---


def sdk_client(status: int, body: dict, requests: list) -> anthropic.Anthropic:
    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(status, json=body)

    return anthropic.Anthropic(
        api_key="sk-ant-test",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    )


def api_message(content: list, stop_reason: str = "end_turn") -> dict:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }


def test_real_sdk_sends_the_expected_request_and_reads_the_structured_answer():
    requests: list[httpx2.Request] = []
    text = json.dumps({"answered": True, "answer": "La visite coûte 300 DH [C5].", "used_documents": ["C5"]})
    client = sdk_client(200, api_message([{"type": "text", "text": text}]), requests)

    generator = ClaudeGenerator(client, "claude-opus-5-5", "low", 4096)

    assert generator.generate("Combien coûte la visite ?", PASSAGES, "fr") == ANSWER
    request = requests[0]
    assert request.url.path == "/v1/messages"
    assert request.headers["anthropic-beta"] == FALLBACK_BETA
    body = json.loads(request.content)
    assert body["fallbacks"] == "default"
    assert body["output_config"]["effort"] == "low"
    schema = body["output_config"]["format"]["schema"]
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"answered", "answer", "used_documents"}


def test_real_sdk_refusal_gives_none():
    client = sdk_client(200, api_message([], stop_reason="refusal"), [])

    assert ClaudeGenerator(client, "claude-opus-5-5", "low", 4096).generate("Question ?", PASSAGES, "fr") is None


@pytest.mark.parametrize(
    ("status", "error_type"),
    [(401, "authentication_error"), (429, "rate_limit_error"), (529, "overloaded_error")],
)
def test_real_sdk_http_errors_give_none(status: int, error_type: str):
    requests: list[httpx2.Request] = []
    body = {"type": "error", "error": {"type": error_type, "message": "simulé"}}
    client = sdk_client(status, body, requests)

    assert ClaudeGenerator(client, "claude-opus-5-5", "low", 4096).generate("Question ?", PASSAGES, "fr") is None
    # max_retries=0 : un seul appel, pour rester dans le délai du Backend
    assert len(requests) == 1


# --- Modèle local servi par Ollama, serveur simulé ---


class FakeOllama:
    """Remplace `urllib.request.urlopen` : enregistre chaque requête, renvoie une réponse fixée."""

    def __init__(self, body: dict | None = None, error: Exception | None = None):
        self.body = body
        self.error = error
        self.requests: list[dict] = []

    def __call__(self, request, timeout: float) -> io.BytesIO:
        self.requests.append({"url": request.full_url, "payload": json.loads(request.data), "timeout": timeout})
        if self.error is not None:
            raise self.error
        return io.BytesIO(json.dumps(self.body).encode("utf-8"))


def ollama_body(answer: GeneratedAnswer, done_reason: str = "stop") -> dict:
    content = answer.model_dump_json()
    return {"model": "qwen3:8b", "message": {"role": "assistant", "content": content}, "done_reason": done_reason}


@pytest.fixture
def ollama(monkeypatch: pytest.MonkeyPatch):
    def install(body: dict | None = None, error: Exception | None = None) -> FakeOllama:
        fake = FakeOllama(body, error)
        monkeypatch.setattr("urllib.request.urlopen", fake)
        return fake

    return install


LOCAL = OllamaGenerator("http://localhost:11434/", "qwen3:8b", 15)


def test_local_request_uses_short_instructions_and_a_structured_format(ollama):
    fake = ollama(ollama_body(ANSWER))

    assert LOCAL.generate("Combien coûte la visite ?", PASSAGES, "fr", "Bonjour") == ANSWER
    request = fake.requests[0]
    payload = request["payload"]
    assert (request["url"], request["timeout"]) == ("http://localhost:11434/api/chat", 15)
    assert payload["model"] == "qwen3:8b"
    assert payload["messages"] == [
        {"role": "system", "content": LOCAL_SYSTEM_PROMPT},
        {"role": "user", "content": build_user_message("Combien coûte la visite ?", PASSAGES, "fr", "Bonjour")},
    ]
    assert payload["format"] == GeneratedAnswer.model_json_schema()
    assert (payload["stream"], payload["think"]) == (False, False)
    # Contexte assez long pour les consignes et cinq passages (celui d'Ollama par défaut les tronque)
    assert payload["options"]["num_ctx"] >= 8192


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (None, urllib.error.URLError("connexion refusée")),
        (None, TimeoutError("délai dépassé")),
        (None, urllib.error.HTTPError("http://localhost:11434/api/chat", 404, "model not found", None, None)),
        ({"message": {"content": "pas du JSON"}}, None),
        ({"message": {"content": '{"answered": true}'}}, None),
        (ollama_body(ANSWER, done_reason="length"), None),
        ({"error": "erreur du serveur"}, None),
    ],
)
def test_failed_local_generation_gives_none(ollama, body: dict | None, error: Exception | None):
    ollama(body, error)

    assert LOCAL.generate("Combien coûte la visite ?", PASSAGES, "fr") is None


def test_local_answer_with_an_invented_amount_is_rejected(ollama):
    ollama(ollama_body(GeneratedAnswer(answered=True, answer="La visite coûte 350 DH [C5].", used_documents=["C5"])))

    assert LOCAL.generate("Combien coûte la visite ?", PASSAGES, "fr") is None


def test_local_refusal_is_kept(ollama):
    refusal = GeneratedAnswer(answered=False, answer="", used_documents=[])
    ollama(ollama_body(refusal))

    assert LOCAL.generate("Quelle voiture acheter ?", PASSAGES, "fr") == refusal


def test_numbers_of_the_passages_and_of_the_question_are_allowed():
    answer = GeneratedAnswer(
        answered=True,
        answer="Pour une voiture de 8 ans, la visite coûte **300 DH** [C5].\n1. Prenez rendez-vous.",
        used_documents=["C5"],
    )

    assert check_generated(answer, "Ma voiture a 8 ans, combien coûte la visite ?", PASSAGES, "fr") is None
    assert check_generated(answer, "Combien coûte la visite ?", PASSAGES, "fr") == "nombres absents des passages : 8"


def test_arabic_question_needs_an_arabic_answer():
    french = GeneratedAnswer(answered=True, answer="La visite coûte 300 DH.", used_documents=["C5"])
    arabic = GeneratedAnswer(answered=True, answer="تكلف الزيارة ٣٠٠ درهم.", used_documents=["C5"])

    assert check_generated(french, "كم تكلف الزيارة التقنية؟", PASSAGES, "ar") is not None
    assert check_generated(arabic, "كم تكلف الزيارة التقنية؟", PASSAGES, "ar") is None


def test_numbers_are_compared_in_a_common_form():
    assert numbers_in("1 400 DH, 0,20 g/l, ٢٠٠ درهم, trois mois") == {"1400", "0.2", "200", "3"}
    # Virgule des milliers d'une réponse en anglais (« 3 500 kg » dans la fiche) ; « 0,500 » : décimal
    assert numbers_in("up to 3,500 kg, 1,250,000 DH, 0,500 g/l, 1,5 m") == {"3500", "1250000", "0.5", "1.5"}
    # Ni numéro de liste, ni renvoi aux fiches, ni lien
    assert numbers_in("1. Voir [C5] et G10 : [site](https://www.narsa.ma/2026/11)") == set()


def test_warm_up_loads_the_model_and_survives_a_missing_server(ollama, caplog: pytest.LogCaptureFixture):
    fake = ollama({"model": "qwen3:8b", "done_reason": "load"})

    LOCAL.warm_up()

    payload = fake.requests[0]["payload"]
    assert (payload["model"], payload["messages"], payload["keep_alive"]) == ("qwen3:8b", [], OLLAMA_KEEP_ALIVE)
    # Mêmes options que les questions : sinon Ollama recharge le modèle à la première question
    assert payload["options"] == OLLAMA_OPTIONS
    ollama(error=urllib.error.URLError("absent"))
    LOCAL.warm_up()
    assert "non chargé" in caplog.text


def test_local_model_is_used_when_ollama_is_configured():
    settings = Settings(_env_file=None, ollama_url="http://localhost:11434", ollama_model="qwen3:8b", llm_timeout=12)

    generator = create_generator(settings)

    assert isinstance(generator, OllamaGenerator)
    assert (generator.url, generator.model, generator.timeout) == ("http://localhost:11434/api/chat", "qwen3:8b", 12)


def test_claude_key_takes_precedence_over_the_local_model():
    settings = Settings(_env_file=None, llm_api_key="sk-ant-test", ollama_url="http://localhost:11434")

    assert isinstance(create_generator(settings), ClaudeGenerator)


def test_ollama_url_must_be_an_http_address():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ollama_url="file:///etc/passwd")


def test_references_to_fiches_not_sent_are_removed(ollama):
    ollama(ollama_body(GeneratedAnswer(answered=True, answer="Oui [C3], 300 DH [C5].", used_documents=["C3", "C5"])))

    generated = LOCAL.generate("Combien coûte la visite ?", PASSAGES, "fr")

    assert generated is not None
    assert (generated.answer, generated.used_documents) == ("Oui, 300 DH [C5].", ["C5"])
