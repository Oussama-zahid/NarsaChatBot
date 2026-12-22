"""Stockage des conversations, des messages et des avis dans la base de données.

Chaque conversation appartient à un compte : toutes les méthodes reçoivent `user_id`, et la
conversation d'un autre compte est « introuvable », comme si elle n'existait pas.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.core.exceptions import ConversationNotFoundError, FeedbackNotAllowedError, MessageNotFoundError
from app.db.models import ConversationRow, ExchangeRow, FeedbackRow
from app.schemas.conversation import Conversation, Feedback, Message

TITLE_MAX_LENGTH = 60
MAIN_SOURCE_MAX_LENGTH = 300  # colonne exchanges.main_source


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def utc_now() -> datetime:
    return datetime.now(UTC)


def derive_title(text: str) -> str:
    """Titre lisible à partir de la première question (sur une ligne, tronqué)."""
    title = " ".join(text.split())
    return title if len(title) <= TITLE_MAX_LENGTH else title[: TITLE_MAX_LENGTH - 1].rstrip() + "…"


def to_feedback(row: FeedbackRow | None) -> Feedback | None:
    return Feedback(rating=row.rating, reported=row.reported, comment=row.comment) if row else None


def _to_conversation(row: ConversationRow) -> Conversation:
    return Conversation(id=row.id, title=row.title, created_at=row.created_at, updated_at=row.updated_at)


def _to_question(row: ExchangeRow) -> Message:
    return Message(id=row.question_id, role="user", content=row.question, created_at=row.asked_at)


def _to_answer(row: ExchangeRow) -> Message:
    return Message(
        id=row.answer_id,
        role="assistant",
        content=row.answer,
        created_at=row.answered_at,
        sources=row.sources,
        trace=row.trace,
        feedback=to_feedback(row.feedback),
    )


class ConversationStore:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def create(self, user_id: str, title: str | None = None) -> Conversation:
        now = utc_now()
        with self._sessions.begin() as session:
            row = ConversationRow(id=new_id("conv"), user_id=user_id, title=title, created_at=now, updated_at=now)
            session.add(row)
            return _to_conversation(row)

    def list_all(self, user_id: str) -> list[Conversation]:
        """Conversations du compte, de la plus récemment active à la plus ancienne."""
        query = (
            select(ConversationRow)
            .where(ConversationRow.user_id == user_id)
            .order_by(ConversationRow.updated_at.desc(), ConversationRow.created_at.desc())
        )
        with self._sessions() as session:
            return [_to_conversation(row) for row in session.scalars(query)]

    def get(self, user_id: str, conversation_id: str) -> Conversation:
        with self._sessions() as session:
            return _to_conversation(self._find(session, user_id, conversation_id))

    def get_messages(self, user_id: str, conversation_id: str) -> list[Message]:
        query = (
            select(ExchangeRow)
            .where(ExchangeRow.conversation_id == conversation_id)
            .order_by(ExchangeRow.number)
            .options(selectinload(ExchangeRow.feedback))
        )
        with self._sessions() as session:
            self._find(session, user_id, conversation_id)  # 404 si inconnue
            return [message for row in session.scalars(query) for message in (_to_question(row), _to_answer(row))]

    def append_exchange(
        self,
        user_id: str,
        conversation_id: str,
        question: Message,
        answer: Message,
        *,
        is_new: bool = False,
        language: str | None = None,
        response_ms: int | None = None,
    ) -> Conversation:
        """Enregistre une question ET sa réponse ensemble (jamais de question orpheline).

        `is_new` : la conversation est créée dans la même transaction que son premier échange.
        """
        trace = answer.trace or {}
        with self._sessions.begin() as session:
            if is_new:
                conversation = ConversationRow(id=conversation_id, user_id=user_id, created_at=question.created_at)
                session.add(conversation)
            else:
                # 404 si elle a été supprimée pendant la génération de la réponse
                conversation = self._find(session, user_id, conversation_id)
            conversation.updated_at = answer.created_at
            conversation.title = conversation.title or derive_title(question.content)
            session.add(
                ExchangeRow(
                    conversation_id=conversation_id,
                    question_id=question.id,
                    question=question.content,
                    asked_at=question.created_at,
                    answer_id=answer.id,
                    answer=answer.content,
                    answered_at=answer.created_at,
                    sources=[source.model_dump() for source in answer.sources],
                    trace=answer.trace,
                    outcome=trace.get("outcome"),
                    main_source=answer.sources[0].title[:MAIN_SOURCE_MAX_LENGTH] if answer.sources else None,
                    language=language,
                    model=trace.get("model"),
                    response_ms=response_ms,
                )
            )
            return _to_conversation(conversation)

    def set_feedback(self, user_id: str, conversation_id: str, message_id: str, feedback: Feedback) -> Message:
        """Remplace l'avis porté sur une réponse de l'assistant et renvoie le message à jour."""
        query = select(ExchangeRow).where(
            ExchangeRow.conversation_id == conversation_id,
            (ExchangeRow.answer_id == message_id) | (ExchangeRow.question_id == message_id),
        )
        with self._sessions.begin() as session:
            self._find(session, user_id, conversation_id)  # 404 si inconnue
            exchange = session.scalar(query)
            if exchange is None:
                raise MessageNotFoundError(detail=f"conversation={conversation_id} message={message_id}")
            if exchange.question_id == message_id:
                raise FeedbackNotAllowedError(detail=f"message={message_id} role=user")
            row = exchange.feedback or FeedbackRow()
            row.rating, row.reported, row.comment = feedback.rating, feedback.reported, feedback.comment
            row.updated_at = utc_now()
            exchange.feedback = row
            return _to_answer(exchange)

    def delete(self, user_id: str, conversation_id: str) -> None:
        """Efface réellement la conversation, ses échanges et leurs avis."""
        with self._sessions.begin() as session:
            session.delete(self._find(session, user_id, conversation_id))

    @staticmethod
    def _find(session: Session, user_id: str, conversation_id: str) -> ConversationRow:
        row = session.get(ConversationRow, conversation_id)
        if row is None or row.user_id != user_id:
            raise ConversationNotFoundError(detail=f"id={conversation_id}")
        return row
