"""Cas d'usage des comptes : s'inscrire, se connecter, retrouver le compte d'un jeton."""

import hmac
from datetime import timedelta

from app.core.config import Settings
from app.core.exceptions import InvalidAdminCodeError, InvalidCredentialsError, NotAuthenticatedError
from app.core.security import create_token, hash_password, read_token, verify_password
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, User
from app.services.attempt_limiter import AttemptLimiter
from app.services.user_store import UserStore

# Une seule clé pour tous les essais de code : changer d'adresse e-mail ne redonne pas d'essais.
# Seules les inscriptions d'administrateur sont freinées, jamais celles des citoyens.
_ADMIN_CODE_KEY = "admin-code"
# Comparée quand l'adresse est inconnue : la réponse prend alors le même temps que pour un vrai compte
_UNKNOWN_ACCOUNT_HASH = hash_password("compte inconnu")


class AuthController:
    def __init__(self, users: UserStore, limiter: AttemptLimiter, settings: Settings) -> None:
        self._users = users
        self._limiter = limiter
        self._settings = settings

    def register(self, payload: RegisterRequest) -> AuthResponse:
        if payload.role == "admin":
            self._check_admin_code(payload.admin_code or "")
        user = self._users.create(
            full_name=payload.full_name,
            email=payload.email,
            password_hash=hash_password(payload.password),
            role=payload.role,
        )
        return self._open_session(user)

    def login(self, payload: LoginRequest) -> AuthResponse:
        key = f"login:{payload.email}"
        self._limiter.check(key)
        found = self._users.get_credentials(payload.email)
        password_hash = found[1] if found else _UNKNOWN_ACCOUNT_HASH
        if not verify_password(payload.password, password_hash) or found is None:
            self._limiter.record_failure(key)
            raise InvalidCredentialsError()
        self._limiter.reset(key)
        user = found[0]
        self._users.record_login(user.id)
        return self._open_session(user)

    def authenticate(self, token: str | None) -> User:
        user_id = read_token(token, secret=self._secret) if token else None
        user = self._users.get(user_id) if user_id else None
        if user is None:
            raise NotAuthenticatedError()
        return user

    def _check_admin_code(self, code: str) -> None:
        self._limiter.check(_ADMIN_CODE_KEY)
        expected = self._settings.admin_signup_code.get_secret_value()
        if not expected or not hmac.compare_digest(code.encode(), expected.encode()):
            self._limiter.record_failure(_ADMIN_CODE_KEY)
            raise InvalidAdminCodeError()

    def _open_session(self, user: User) -> AuthResponse:
        lifetime = timedelta(hours=self._settings.jwt_lifetime_hours)
        token, expires_at = create_token(user.id, secret=self._secret, lifetime=lifetime)
        return AuthResponse(access_token=token, expires_at=expires_at, user=user)

    @property
    def _secret(self) -> str:
        return self._settings.jwt_secret.get_secret_value()
