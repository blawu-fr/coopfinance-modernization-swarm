"""Member-scoped finance routes: summary, savings, contributions, and loans."""

from datetime import date

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from backend.app.auth import CurrentUser, DbSession
from backend.app.models import Ahorro, Aportacion, Prestamo, PrestamoCuota
from backend.app.schemas import (
    AhorroOut,
    AportacionOut,
    FinanceSummaryOut,
    PrestamoOut,
)
from backend.app.services.loan_service import serialize_prestamo

router = APIRouter(prefix="/finances", tags=["finances"])


@router.get("/summary", response_model=FinanceSummaryOut)
def get_finance_summary(
    current_user: CurrentUser,
    db: DbSession,
) -> FinanceSummaryOut:
    """Return aggregated balances, counts, and next due installment date."""
    uid = current_user.usuario_id

    total_ahorros, cantidad_ahorros = db.execute(
        select(
            func.coalesce(func.sum(Ahorro.monto), 0),
            func.count(Ahorro.ahorro_id),
        ).where(Ahorro.usuario_id == uid)
    ).one()

    total_aportaciones, cantidad_aportaciones = db.execute(
        select(
            func.coalesce(func.sum(Aportacion.monto), 0),
            func.count(Aportacion.aportacion_id),
        ).where(Aportacion.usuario_id == uid)
    ).one()

    total_prestamos, cantidad_prestamos = db.execute(
        select(
            func.coalesce(func.sum(Prestamo.monto), 0),
            func.count(Prestamo.prestamo_id),
        ).where(Prestamo.usuario_id == uid)
    ).one()

    today = date.today()
    proximo_pago = db.execute(
        select(PrestamoCuota.fecha_pago)
        .join(Prestamo, PrestamoCuota.prestamo_id == Prestamo.prestamo_id)
        .where(
            Prestamo.usuario_id == uid,
            PrestamoCuota.fecha_pago >= today,
        )
        .order_by(PrestamoCuota.fecha_pago.asc())
        .limit(1)
    ).scalar_one_or_none()

    return FinanceSummaryOut(
        total_ahorros=float(total_ahorros),
        total_aportaciones=float(total_aportaciones),
        total_prestamos=float(total_prestamos),
        proximo_pago=proximo_pago,
        cantidad_ahorros=int(cantidad_ahorros),
        cantidad_aportaciones=int(cantidad_aportaciones),
        cantidad_prestamos=int(cantidad_prestamos),
    )


@router.get("/savings", response_model=list[AhorroOut])
def list_savings(
    current_user: CurrentUser,
    db: DbSession,
) -> list[Ahorro]:
    """List savings ledger entries scoped to the authenticated member."""
    stmt = (
        select(Ahorro)
        .where(Ahorro.usuario_id == current_user.usuario_id)
        .order_by(Ahorro.fecha_ahorro.desc(), Ahorro.ahorro_id.desc())
    )
    return list(db.execute(stmt).scalars().all())


@router.get("/contributions", response_model=list[AportacionOut])
def list_contributions(
    current_user: CurrentUser,
    db: DbSession,
) -> list[Aportacion]:
    """List contribution ledger entries scoped to the authenticated member."""
    stmt = (
        select(Aportacion)
        .where(Aportacion.usuario_id == current_user.usuario_id)
        .order_by(Aportacion.fecha_aportacion.desc(), Aportacion.aportacion_id.desc())
    )
    return list(db.execute(stmt).scalars().all())


@router.get("/loans", response_model=list[PrestamoOut])
def list_loans(
    current_user: CurrentUser,
    db: DbSession,
) -> list[PrestamoOut]:
    """List loans with ordered installment schedules and next payment dates."""
    stmt = (
        select(Prestamo)
        .options(selectinload(Prestamo.cuotas))
        .where(Prestamo.usuario_id == current_user.usuario_id)
        .order_by(Prestamo.prestamo_id.desc())
    )
    loans = db.execute(stmt).scalars().all()
    return [serialize_prestamo(loan) for loan in loans]
