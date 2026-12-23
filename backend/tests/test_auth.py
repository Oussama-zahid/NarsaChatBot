"""Tests des comptes : inscription, connexion, rôles et protection des routes."""

from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import TooManyAttemptsError
from app.core.security import create_token, hash_password, read_token, verify_password
from app.services.attempt_limiter import AttemptLimiter
from tests.conftest import ADMIN_CODE, PASSWORD, register

REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"
ME = "/api/auth/me"

SARA = {"full_name": "Sara Alami", "email": "sara@example.ma", "password": PASSWORD}


def error_code(response) -> str:
    return response.json()["error"]["code"]


def test_register_creates_a_connected_citizen(anonymous):
    response = anonymous.post(REGISTER, json={**SARA, "full_name": "  Sara   Alami ", "email": " Sara@Example.MA "})

    assert response.status_code == 201
    data = response.json()
    assert data["token_type"] == "bearer"
    assert {k: data["user"][k] for k in ("full_name", "email", "role")} == {
        "full_name": "Sara Alami",
        "email": "sara@example.ma",
        "role": "citizen",
    }
    assert "password" not in response.text
    me = anonymous.get(ME, headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.json()["id"] == data["user"]["id"]


def test_email_can_only_be_used_once(anonymous):
    register(anonymous, "sara@example.ma")

    response = anonymous.post(REGISTER, json={**SARA, "email": "SARA@example.ma"})

    assert response.status_code == 409
    assert error_code(response) == "EMAIL_ALREADY_USED"


@pytest.mark.parametrize(
    "change",
    [
        {"email": "sans-arobase"},
        {"email": "a@b"},
        {"email": "a@b@c.ma"},
        {"email": "a b@c.ma"},
        {"email": "@c.ma"},
        {"password": "court"},
        {"password": "x" * 129},
        {"full_name": "  "},
        {"role": "superadmin"},
    ],
)
def test_invalid_registration_is_refused(anonymous, change):
    response = anonymous.post(REGISTER, json={**SARA, **change})

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_ERROR"


def test_admin_registration_requires_the_secret_code(anonymous):
    for code in ({}, {"admin_code": ""}, {"admin_code": "faux"}):
        response = anonymous.post(REGISTER, json={**SARA, "role": "admin", **code})
        assert response.status_code == 403
        assert error_code(response) == "INVALID_ADMIN_CODE"

    # Le refus n'a créé aucun compte : la même adresse reste libre
    response = anonymous.post(REGISTER, json={**SARA, "role": "admin", "admin_code": ADMIN_CODE})
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "admin"


def test_admin_code_cannot_be_guessed_by_changing_email(anonymous):
    for attempt in range(5):
        anonymous.post(REGISTER, json={**SARA, "email": f"a{attempt}@x.ma", "role": "admin", "admin_code": "faux"})

    blocked = anonymous.post(REGISTER, json={**SARA, "role": "admin", "admin_code": ADMIN_CODE})
    assert blocked.status_code == 429
    assert error_code(blocked) == "TOO_MANY_ATTEMPTS"
    # Les citoyens peuvent toujours s'inscrire
    assert anonymous.post(REGISTER, json=SARA).status_code == 201


def test_without_configured_code_nobody_becomes_admin(anonymous, settings):
    settings.admin_signup_code = type(settings.admin_signup_code)("")

    response = anonymous.post(REGISTER, json={**SARA, "role": "admin", "admin_code": ""})

    assert response.status_code == 403


def test_a_citizen_cannot_smuggle_the_admin_role(anonymous):
    """Le code n'a d'effet que si le rôle est demandé ; le rôle n'est jamais accordé sans lui."""
    response = anonymous.post(REGISTER, json={**SARA, "admin_code": ADMIN_CODE})
    assert response.json()["user"]["role"] == "citizen"


def test_login(anonymous):
    register(anonymous, "sara@example.ma")

    response = anonymous.post(LOGIN, json={"email": "SARA@example.ma", "password": PASSWORD})

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "sara@example.ma"


def test_wrong_password_and_unknown_account_get_the_same_answer(anonymous):
    register(anonymous, "sara@example.ma")

    wrong = anonymous.post(LOGIN, json={"email": "sara@example.ma", "password": "mauvais"})
    unknown = anonymous.post(LOGIN, json={"email": "personne@example.ma", "password": "mauvais"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert error_code(wrong) == "INVALID_CREDENTIALS"


def test_login_is_blocked_after_five_failures(anonymous):
    register(anonymous, "sara@example.ma")
    register(anonymous, "omar@example.ma")
    for _ in range(5):
        anonymous.post(LOGIN, json={"email": "sara@example.ma", "password": "mauvais"})

    assert anonymous.post(LOGIN, json={"email": "sara@example.ma", "password": PASSWORD}).status_code == 429
    assert anonymous.post(LOGIN, json={"email": "omar@example.ma", "password": PASSWORD}).status_code == 200


def test_successful_login_clears_previous_failures(anonymous):
    register(anonymous, "sara@example.ma")
    for _ in range(2):
        for _ in range(4):
            anonymous.post(LOGIN, json={"email": "sara@example.ma", "password": "mauvais"})
        assert anonymous.post(LOGIN, json={"email": "sara@example.ma", "password": PASSWORD}).status_code == 200


def test_limiter_forgets_failures_after_the_window():
    now = [0.0]
    limiter = AttemptLimiter(max_failures=1, window_s=60, clock=lambda: now[0])
    limiter.record_failure("a")
    with pytest.raises(TooManyAttemptsError):
        limiter.check("a")

    now[0] = 61
    limiter.check("a")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", ME),
        ("POST", "/api/chat/message"),
        ("GET", "/api/conversations"),
        ("POST", "/api/conversations"),
        ("GET", "/api/conversations/x/messages"),
        ("DELETE", "/api/conversations/x"),
        ("PUT", "/api/conversations/x/messages/y/feedback"),
        ("GET", "/api/admin/overview"),
        ("GET", "/api/admin/questions"),
        ("GET", "/api/admin/users"),
    ],
)
def test_routes_require_a_login(anonymous, method, path):
    for headers in ({}, {"Authorization": "Bearer faux.jeton.signé".encode()}, {"Authorization": "Basic abc"}):
        response = anonymous.request(method, path, headers=headers, json={"message": "Q"} if method != "GET" else None)
        assert response.status_code == 401
        assert error_code(response) == "NOT_AUTHENTICATED"
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_health_stays_public(anonymous):
    assert anonymous.get("/api/chat/health").status_code == 200


def test_token_is_refused_when_expired_or_signed_with_another_key():
    secret, other = "a" * 32, "b" * 32
    valid, _ = create_token("user_1", secret=secret, lifetime=timedelta(hours=1))
    expired, _ = create_token("user_1", secret=secret, lifetime=timedelta(seconds=-1))

    assert read_token(valid, secret=secret) == "user_1"
    assert read_token(valid, secret=other) is None
    assert read_token(expired, secret=secret) is None


def test_password_hash_is_salted_and_verifiable():
    first, second = hash_password("été 2026"), hash_password("été 2026")

    assert first != second
    assert "2026" not in first
    assert verify_password("été 2026", first)
    assert not verify_password("ete 2026", first)


def test_short_jwt_secret_is_refused_at_startup():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, jwt_secret="trop court")
