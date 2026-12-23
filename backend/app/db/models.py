"""Tables de la base de données (SQL Server en service, SQLite dans les tests).

    users ──< conversations ──< exchanges ──○ feedbacks

Un échange est une question ET sa réponse, sur une seule ligne : il n'existe jamais de question
sans réponse, et la page d'administration se lit sans recoller des messages entre eux.

Tous les textes sont en `Unicode` (NVARCHAR) : les questions sont posées en français comme en arabe.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, TypeDecorator, Unicode, UnicodeText
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ID = Unicode(40)


class UtcDateTime(TypeDecorator):
    """Date enregistrée en UTC, toujours rendue avec son fuseau (DATETIME2 sous SQL Server)."""

    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(mssql.DATETIME2(3) if dialect.name == "mssql" else DateTime())

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        return value.astimezone(UTC).replace(tzinfo=None) if value else None

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        return value.replace(tzinfo=UTC) if value else None


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('citizen', 'admin')", name="ck_users_role"),)

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    full_name: Mapped[str] = mapped_column(Unicode(100))
    email: Mapped[str] = mapped_column(Unicode(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Unicode(255))
    role: Mapped[str] = mapped_column(Unicode(20))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    last_login_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class ConversationRow(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str | None] = mapped_column(Unicode(200))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime)

    user: Mapped[UserRow] = relationship()
    # Supprimer une conversation supprime ses échanges et leurs avis
    exchanges: Mapped[list["ExchangeRow"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ExchangeRow.number"
    )


class ExchangeRow(Base):
    __tablename__ = "exchanges"

    # Numéro croissant : donne l'ordre des échanges, même à la milliseconde près
    number: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)

    question_id: Mapped[str] = mapped_column(ID, unique=True)
    question: Mapped[str] = mapped_column(UnicodeText)
    asked_at: Mapped[datetime] = mapped_column(UtcDateTime, index=True)

    answer_id: Mapped[str] = mapped_column(ID, unique=True)
    answer: Mapped[str] = mapped_column(UnicodeText)
    answered_at: Mapped[datetime] = mapped_column(UtcDateTime)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    trace: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))

    # Recopiés de la réponse de l'AI Engine : ce que filtrent et comptent les statistiques
    outcome: Mapped[str | None] = mapped_column(Unicode(20))
    # Fiche citée en premier : donne le sujet de la question. Les thèmes de la trace ne le donnent
    # que pour le code de la route (rien pour la carte grise ni pour la visite technique).
    main_source: Mapped[str | None] = mapped_column(Unicode(300))
    language: Mapped[str | None] = mapped_column(Unicode(10))
    model: Mapped[str | None] = mapped_column(Unicode(100))
    response_ms: Mapped[int | None]

    conversation: Mapped[ConversationRow] = relationship(back_populates="exchanges")
    feedback: Mapped["FeedbackRow | None"] = relationship(cascade="all, delete-orphan")


class FeedbackRow(Base):
    __tablename__ = "feedbacks"
    __table_args__ = (CheckConstraint("rating IN ('up', 'down')", name="ck_feedbacks_rating"),)

    exchange_number: Mapped[int] = mapped_column(ForeignKey("exchanges.number"), primary_key=True)
    rating: Mapped[str | None] = mapped_column(Unicode(10))
    reported: Mapped[bool]
    comment: Mapped[str | None] = mapped_column(Unicode(1000))
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime)
