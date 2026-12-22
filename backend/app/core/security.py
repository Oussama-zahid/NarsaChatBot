"""Mots de passe et jetons de connexion.

- Mot de passe : jamais enregistré ; seule son empreinte scrypt (lente, salée) l'est.
- Jeton : JWT signé (HS256) qui ne contient que l'identifiant du compte et sa date de fin. Le rôle
  n'y figure pas : il est relu en base à chaque requête.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt

# Paramètres recommandés par l'OWASP pour scrypt (16 Mo de mémoire par calcul)
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 5
_ALGORITHM = "HS256"


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    """Empreinte « scrypt$n$r$p$sel$clé » : les paramètres y sont, ils pourront donc évoluer."""
    salt = secrets.token_bytes(16)
    key = _scrypt(password, salt, _SCRYPT_N, _SCRYPT_R, _SCRYPT_P)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${key.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    _, n, r, p, salt, key = password_hash.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p)), bytes.fromhex(key))


def create_token(user_id: str, *, secret: str, lifetime: timedelta) -> tuple[str, datetime]:
    now = datetime.now(UTC)
    expires_at = now + lifetime
    return jwt.encode({"sub": user_id, "iat": now, "exp": expires_at}, secret, algorithm=_ALGORITHM), expires_at


def read_token(token: str, *, secret: str) -> str | None:
    """Identifiant du compte, ou None si le jeton est expiré, modifié ou illisible."""
    try:
        return jwt.decode(token, secret, algorithms=[_ALGORITHM], options={"require": ["sub", "exp"]})["sub"]
    except jwt.InvalidTokenError:
        return None
