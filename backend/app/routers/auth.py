"""Authentication routes: registration, login, and current user profile."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.auth import (
    CurrentUser,
    DbSession,
    create_access_token,
    hash_password,
    verify_password,
)
from backend.app.models import Usuario
from backend.app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: DbSession) -> Usuario:
    """Register a new cooperative member account with role 0."""
    normalized_email = payload.email.strip().lower()
    existing = db.execute(
        select(Usuario).where(Usuario.email == normalized_email)
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El correo electrónico ya está registrado.",
        )

    user = Usuario(
        email=normalized_email,
        contrasena=hash_password(payload.password),
        id_rol=0,
        nombre=payload.nombre,
        edad=payload.edad,
        direccion=payload.direccion,
        telefono=payload.telefono,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El correo electrónico ya está registrado.",
        ) from exc
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    """Authenticate a user and issue a signed Bearer JWT token."""
    normalized_email = payload.email.strip().lower()
    stmt = select(Usuario).where(Usuario.email == normalized_email)
    user = db.execute(stmt).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.contrasena):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(subject=user.usuario_id, id_rol=user.id_rol)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: CurrentUser) -> Usuario:
    """Return the authenticated member's profile."""
    return current_user
