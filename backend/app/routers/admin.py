"""Administrator routes for user CRUD, loan origination, and reminders."""

import smtplib
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from backend.app.auth import AdminUser, DbSession, hash_password
from backend.app.models import Prestamo, Usuario
from backend.app.schemas import (
    PrestamoCreateRequest,
    PrestamoOut,
    ReminderOut,
    ReminderSendRequest,
    ReminderSendResponse,
    UserCreateRequest,
    UserOut,
    UserUpdateRequest,
    UserWithLoansOut,
)
from backend.app.services.loan_service import (
    create_loan_with_schedule,
    serialize_prestamo,
)
from backend.app.services.reminder_service import (
    dispatch_reminder_emails,
    get_due_tomorrow_reminders,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[UserWithLoansOut])
def list_users(
    _current_admin: AdminUser,
    db: DbSession,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[UserWithLoansOut]:
    """List users with their roles and eager-loaded loans and schedules."""
    stmt = (
        select(Usuario)
        .options(selectinload(Usuario.prestamos).selectinload(Prestamo.cuotas))
        .order_by(Usuario.usuario_id.asc())
        .offset(skip)
        .limit(limit)
    )
    users = db.execute(stmt).scalars().all()
    return [
        UserWithLoansOut(
            usuario_id=user.usuario_id,
            email=user.email,
            id_rol=user.id_rol,
            nombre=user.nombre,
            edad=user.edad,
            direccion=user.direccion,
            telefono=user.telefono,
            prestamos=[serialize_prestamo(loan) for loan in user.prestamos],
        )
        for user in users
    ]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    _current_admin: AdminUser,
    db: DbSession,
) -> Usuario:
    """Create a new member or administrator account."""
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
        id_rol=payload.id_rol,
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


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    _current_admin: AdminUser,
    db: DbSession,
) -> Usuario:
    """Update profile attributes (and optionally role) for an existing user."""
    user = db.get(Usuario, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado.",
        )

    normalized_email = payload.email.strip().lower()
    if normalized_email != user.email:
        existing = db.execute(
            select(Usuario).where(
                Usuario.email == normalized_email,
                Usuario.usuario_id != user_id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="El correo electrónico ya está registrado.",
            )

    user.email = normalized_email
    user.nombre = payload.nombre
    user.edad = payload.edad
    user.direccion = payload.direccion
    user.telefono = payload.telefono
    if payload.id_rol is not None:
        user.id_rol = payload.id_rol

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


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    current_admin: AdminUser,
    db: DbSession,
) -> Response:
    """Delete a user account and cascade-remove linked financial records."""
    if user_id == current_admin.usuario_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes eliminar tu propia cuenta de administrador.",
        )

    user = db.get(Usuario, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado.",
        )

    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/loans", response_model=PrestamoOut, status_code=status.HTTP_201_CREATED)
def create_loan(
    payload: PrestamoCreateRequest,
    _current_admin: AdminUser,
    db: DbSession,
) -> PrestamoOut:
    """Originate a loan with generated installments and account deposit."""
    try:
        prestamo = create_loan_with_schedule(db, payload)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return serialize_prestamo(prestamo)


@router.get("/reminders/due-tomorrow", response_model=list[ReminderOut])
def preview_due_tomorrow_reminders(
    _current_admin: AdminUser,
    db: DbSession,
    reference_date: Annotated[date | None, Query()] = None,
) -> list[ReminderOut]:
    """List installments due the day after reference_date (defaults to today)."""
    return get_due_tomorrow_reminders(db, reference_date=reference_date)


@router.post("/reminders/send", response_model=ReminderSendResponse)
def send_due_tomorrow_reminders(
    _current_admin: AdminUser,
    db: DbSession,
    payload: ReminderSendRequest | None = None,
) -> ReminderSendResponse:
    """Dispatch payment reminder emails via SMTP or log simulated delivery."""
    ref_date = payload.reference_date if payload is not None else None
    try:
        return dispatch_reminder_emails(db, reference_date=ref_date)
    except (smtplib.SMTPException, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudieron enviar los recordatorios por correo.",
        ) from exc
