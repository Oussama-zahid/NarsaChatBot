"""Routes HTTP de la page d'administration, utilisées par frontend/src/services/http/adminApi.js.

Lecture seule, et réservées aux administrateurs : le contrôle est posé sur le routeur, une route
ajoutée ici est donc protégée d'office.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_statistics, require_admin
from app.schemas.admin import Overview, QuestionPage, UserPage
from app.services.statistics import MAX_DAYS, StatisticsService

router = APIRouter(
    prefix="/admin",
    tags=["administration"],
    dependencies=[Depends(require_admin)],
    responses={401: {"description": "Non connecté"}, 403: {"description": "Réservé aux administrateurs"}},
)

Statistics = Annotated[StatisticsService, Depends(get_statistics)]
Page = Annotated[int, Query(ge=1, le=100_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
Search = Annotated[str | None, Query(max_length=200)]


@router.get("/overview", response_model=Overview)
def overview(statistics: Statistics, days: Annotated[int, Query(ge=1, le=MAX_DAYS)] = 30) -> Overview:
    """Statistiques des `days` derniers jours, aujourd'hui compris."""
    return statistics.overview(days)


@router.get("/questions", response_model=QuestionPage)
def questions(
    statistics: Statistics,
    page: Page = 1,
    page_size: PageSize = 20,
    search: Search = None,
    outcome: Literal["answered", "not_found", "off_topic", "small_talk"] | None = None,
    rating: Literal["up", "down"] | None = None,
    reported: bool | None = None,
) -> QuestionPage:
    """Questions de tous les comptes, avec la réponse donnée et l'avis reçu."""
    return statistics.questions(
        page=page, page_size=page_size, search=search, outcome=outcome, rating=rating, reported=reported
    )


@router.get("/users", response_model=UserPage)
def users(statistics: Statistics, page: Page = 1, page_size: PageSize = 20, search: Search = None) -> UserPage:
    return statistics.users(page=page, page_size=page_size, search=search)
