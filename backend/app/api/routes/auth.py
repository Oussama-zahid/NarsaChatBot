"""Routes HTTP des comptes, utilisées par frontend/src/services/http/authApi.js.

La déconnexion n'a pas de route : le Frontend oublie simplement son jeton.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.dependencies import CurrentUser, get_auth_controller
from app.controllers.auth_controller import AuthController
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, User

router = APIRouter(prefix="/auth", tags=["comptes"])

Controller = Annotated[AuthController, Depends(get_auth_controller)]
TOO_MANY = {429: {"description": "Trop de tentatives"}}


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        403: {"description": "Code administrateur incorrect"},
        409: {"description": "Adresse e-mail déjà utilisée"},
        **TOO_MANY,
    },
)
def register(payload: RegisterRequest, controller: Controller) -> AuthResponse:
    """Crée un compte et le connecte. Le rôle « admin » exige le code secret du serveur."""
    return controller.register(payload)


@router.post(
    "/login",
    response_model=AuthResponse,
    responses={401: {"description": "Adresse e-mail ou mot de passe incorrect"}, **TOO_MANY},
)
def login(payload: LoginRequest, controller: Controller) -> AuthResponse:
    return controller.login(payload)


@router.get("/me", response_model=User, responses={401: {"description": "Jeton absent ou expiré"}})
def me(user: CurrentUser) -> User:
    """Compte à qui appartient le jeton."""
    return user
