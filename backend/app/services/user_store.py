"""Stockage des comptes (citoyens et administrateurs) dans la base de données."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import EmailAlreadyUsedError
from app.db.models import UserRow
from app.schemas.auth import Role, User
from app.services.conversation_store import new_id, utc_now


def to_user(row: UserRow) -> User:
    return User(id=row.id, full_name=row.full_name, email=row.email, role=row.role, created_at=row.created_at)


class UserStore:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def create(self, *, full_name: str, email: str, password_hash: str, role: Role) -> User:
        now = utc_now()
        row = UserRow(
            id=new_id("user"),
            full_name=full_name,
            email=email,
            password_hash=password_hash,
            role=role,
            created_at=now,
            last_login_at=now,
        )
        try:
            with self._sessions.begin() as session:
                session.add(row)
        except IntegrityError as exc:
            # La contrainte d'unicité tranche aussi entre deux inscriptions simultanées
            raise EmailAlreadyUsedError() from exc
        return to_user(row)

    def get(self, user_id: str) -> User | None:
        with self._sessions() as session:
            row = session.get(UserRow, user_id)
            return to_user(row) if row else None

    def get_credentials(self, email: str) -> tuple[User, str] | None:
        """Compte et empreinte de son mot de passe, ou None si l'adresse est inconnue."""
        with self._sessions() as session:
            row = session.scalar(select(UserRow).where(UserRow.email == email))
            return (to_user(row), row.password_hash) if row else None

    def record_login(self, user_id: str) -> None:
        with self._sessions.begin() as session:
            row = session.get(UserRow, user_id)
            if row:
                row.last_login_at = utc_now()
