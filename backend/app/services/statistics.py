"""Lecture de tout le système pour la page d'administration : statistiques, questions, comptes.

Les jours sont ceux du Maroc : une question posée à 0 h 30 à Rabat ne compte pas pour la veille.
"""

from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, joinedload, sessionmaker

from app.db.models import ConversationRow, ExchangeRow, FeedbackRow, UserRow
from app.schemas.admin import (
    AdminQuestion,
    AdminUser,
    DayCount,
    NamedCount,
    Overview,
    QuestionPage,
    Satisfaction,
    Totals,
    UserPage,
)
from app.services.conversation_store import to_feedback, utc_now
from app.services.user_store import to_user

TIMEZONE = ZoneInfo("Africa/Casablanca")
# Période la plus longue d'une vue d'ensemble : un an
MAX_DAYS = 365


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _named_counts(values: Counter[str]) -> list[NamedCount]:
    return [NamedCount(name=name, count=count) for name, count in values.most_common()]


class StatisticsService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def overview(self, days: int, *, now: datetime | None = None) -> Overview:
        today = (now or utc_now()).astimezone(TIMEZONE).date()
        first_day = today - timedelta(days=days - 1)
        # Une seule lecture, sans les textes : les comptes se font ensuite en mémoire
        query = (
            select(
                ExchangeRow.asked_at,
                ExchangeRow.outcome,
                ExchangeRow.main_source,
                ExchangeRow.language,
                ExchangeRow.response_ms,
                ConversationRow.user_id,
                FeedbackRow.rating,
                FeedbackRow.reported,
            )
            .join(ExchangeRow.conversation)
            .outerjoin(ExchangeRow.feedback)
            .where(ExchangeRow.asked_at >= _start_of(first_day))
        )
        with self._sessions() as session:
            rows = session.execute(query).all()
            totals = self._totals(session)

        outcomes = Counter(row.outcome for row in rows if row.outcome)
        ratings = Counter(row.rating for row in rows if row.rating)
        durations = [row.response_ms for row in rows if row.response_ms is not None]
        return Overview(
            days=days,
            totals=totals,
            questions=len(rows),
            active_users=len({row.user_id for row in rows}),
            answer_rate=_ratio(outcomes["answered"], outcomes["answered"] + outcomes["not_found"]),
            average_response_ms=round(sum(durations) / len(durations)) if durations else None,
            satisfaction=Satisfaction(
                up=ratings["up"],
                down=ratings["down"],
                reported=sum(bool(row.reported) for row in rows),
                rate=_ratio(ratings["up"], ratings["up"] + ratings["down"]),
            ),
            per_day=self._per_day(rows, first_day, today),
            outcomes=_named_counts(outcomes),
            main_sources=_named_counts(Counter(row.main_source for row in rows if row.main_source)),
            languages=_named_counts(Counter(row.language for row in rows if row.language)),
        )

    def questions(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        outcome: str | None = None,
        rating: str | None = None,
        reported: bool | None = None,
    ) -> QuestionPage:
        """Questions de tous les comptes, de la plus récente à la plus ancienne."""
        query = select(ExchangeRow).join(ExchangeRow.conversation).join(ConversationRow.user)
        query = query.outerjoin(ExchangeRow.feedback)
        if search:
            # autoescape : « % » et « _ » sont cherchés tels quels
            query = query.where(
                ExchangeRow.question.contains(search, autoescape=True)
                | UserRow.full_name.contains(search, autoescape=True)
                | UserRow.email.contains(search, autoescape=True)
            )
        if outcome:
            query = query.where(ExchangeRow.outcome == outcome)
        if rating:
            query = query.where(FeedbackRow.rating == rating)
        if reported is not None:
            query = query.where(func.coalesce(FeedbackRow.reported, False) == reported)
        page_query = query.order_by(ExchangeRow.number.desc()).options(
            joinedload(ExchangeRow.feedback),
            joinedload(ExchangeRow.conversation).joinedload(ConversationRow.user),
        )
        with self._sessions() as session:
            total = _count(session, query.with_only_columns(ExchangeRow.number))
            rows = session.scalars(page_query.offset((page - 1) * page_size).limit(page_size)).all()
            return QuestionPage(
                questions=[_to_admin_question(row) for row in rows], total=total, page=page, page_size=page_size
            )

    def users(self, *, page: int, page_size: int, search: str | None = None) -> UserPage:
        """Comptes, du plus récent au plus ancien, avec leur nombre de questions."""
        asked = (
            select(func.count(ExchangeRow.number))
            .join(ExchangeRow.conversation)
            .where(ConversationRow.user_id == UserRow.id)
            .scalar_subquery()
        )
        query = select(UserRow, asked)
        if search:
            query = query.where(
                UserRow.full_name.contains(search, autoescape=True) | UserRow.email.contains(search, autoescape=True)
            )
        page_query = query.order_by(UserRow.created_at.desc(), UserRow.id)
        with self._sessions() as session:
            total = _count(session, query.with_only_columns(UserRow.id))
            rows = session.execute(page_query.offset((page - 1) * page_size).limit(page_size)).all()
            users = [
                AdminUser(**to_user(row).model_dump(), last_login_at=row.last_login_at, questions=questions)
                for row, questions in rows
            ]
        return UserPage(users=users, total=total, page=page, page_size=page_size)

    @staticmethod
    def _totals(session: Session) -> Totals:
        by_role = session.execute(select(UserRow.role, func.count()).group_by(UserRow.role))
        roles = {role: count for role, count in by_role}
        return Totals(
            citizens=roles.get("citizen", 0),
            admins=roles.get("admin", 0),
            conversations=session.scalar(select(func.count(ConversationRow.id))) or 0,
            questions=session.scalar(select(func.count(ExchangeRow.number))) or 0,
        )

    @staticmethod
    def _per_day(rows, first_day: date, last_day: date) -> list[DayCount]:
        """Un élément par jour, y compris les jours sans question."""
        questions: Counter[date] = Counter()
        not_found: Counter[date] = Counter()
        for row in rows:
            day = row.asked_at.astimezone(TIMEZONE).date()
            questions[day] += 1
            not_found[day] += row.outcome == "not_found"
        # Boucle bornée par une constante, jamais par la valeur reçue dans l'URL
        calendar = (first_day + timedelta(days=offset) for offset in range(MAX_DAYS))
        return [
            DayCount(day=day, questions=questions[day], not_found=not_found[day]) for day in calendar if day <= last_day
        ]


def _start_of(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=TIMEZONE).astimezone(UTC)


def _count(session: Session, query: Select) -> int:
    return session.scalar(select(func.count()).select_from(query.subquery())) or 0


def _to_admin_question(row: ExchangeRow) -> AdminQuestion:
    return AdminQuestion(
        id=row.answer_id,
        asked_at=row.asked_at,
        question=row.question,
        answer=row.answer,
        outcome=row.outcome,
        language=row.language,
        model=row.model,
        response_ms=row.response_ms,
        sources=row.sources,
        feedback=to_feedback(row.feedback),
        user=to_user(row.conversation.user),
    )
