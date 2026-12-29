"""Loan origination and installment schedule generation services."""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.models import Ahorro, Aportacion, Prestamo, PrestamoCuota, Usuario
from backend.app.schemas import CuotaOut, PrestamoCreateRequest, PrestamoOut


def _to_money(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_installment_amount(
    monto: float,
    tasa_interes: float,
    plazo: int,
) -> Decimal:
    """Compute installment payment using the legacy 1:1 port formula."""
    monto_cuota = (float(monto) * (float(tasa_interes) / 100.0) * plazo) / plazo
    return _to_money(monto_cuota)


def generate_schedule(
    monto: float,
    tasa_interes: float,
    plazo: int,
    fecha_pago_prestamo: date,
) -> list[tuple[int, date, Decimal]]:
    """Build installment schedule rows advancing 31 days per period (legacy port)."""
    monto_cuota = calculate_installment_amount(monto, tasa_interes, plazo)
    schedule: list[tuple[int, date, Decimal]] = []
    fecha_pago = fecha_pago_prestamo
    for numero_cuota in range(1, plazo + 1):
        schedule.append((numero_cuota, fecha_pago, monto_cuota))
        fecha_pago = fecha_pago + timedelta(days=31)
    return schedule


def compute_next_payment_date(
    cuotas: list[PrestamoCuota],
    reference_date: date | None = None,
) -> date | None:
    """Return the earliest installment due on or after reference_date, or None."""
    today = reference_date or date.today()
    upcoming = [cuota.fecha_pago for cuota in cuotas if cuota.fecha_pago >= today]
    return min(upcoming) if upcoming else None


def serialize_prestamo(
    prestamo: Prestamo,
    reference_date: date | None = None,
) -> PrestamoOut:
    """Serialize a loan ORM instance with ordered installments and next due date."""
    ordered_cuotas = sorted(prestamo.cuotas, key=lambda item: item.numero_cuota)
    return PrestamoOut(
        prestamo_id=prestamo.prestamo_id,
        usuario_id=prestamo.usuario_id,
        monto=float(prestamo.monto),
        tasa_interes=float(prestamo.tasa_interes),
        plazo=prestamo.plazo,
        fecha_prestamo=prestamo.fecha_prestamo,
        fecha_pago_prestamo=prestamo.fecha_pago_prestamo,
        tipo_cuenta="Ahorros" if prestamo.tipo_cuenta == "Ahorros" else "Aportaciones",
        fecha_siguiente_pago=compute_next_payment_date(
            ordered_cuotas,
            reference_date=reference_date,
        ),
        cuotas=[CuotaOut.model_validate(cuota) for cuota in ordered_cuotas],
    )


def create_loan_with_schedule(
    db: Session,
    payload: PrestamoCreateRequest,
) -> Prestamo:
    """Persist a loan, its installments, and the matching account deposit atomically."""
    user = db.get(Usuario, payload.usuario_id)
    if user is None:
        raise LookupError(f"Usuario {payload.usuario_id} no encontrado.")

    monto_decimal = _to_money(payload.monto)
    tasa_decimal = Decimal(str(payload.tasa_interes)).quantize(
        Decimal("0.0001"),
        rounding=ROUND_HALF_UP,
    )

    try:
        prestamo = Prestamo(
            usuario_id=payload.usuario_id,
            monto=monto_decimal,
            tasa_interes=tasa_decimal,
            plazo=payload.plazo,
            fecha_prestamo=payload.fecha_prestamo,
            fecha_pago_prestamo=payload.fecha_pago_prestamo,
            tipo_cuenta=payload.tipo_cuenta,
        )
        db.add(prestamo)
        db.flush()

        cuotas_data = generate_schedule(
            monto=payload.monto,
            tasa_interes=payload.tasa_interes,
            plazo=payload.plazo,
            fecha_pago_prestamo=payload.fecha_pago_prestamo,
        )
        cuotas = [
            PrestamoCuota(
                prestamo_id=prestamo.prestamo_id,
                numero_cuota=numero_cuota,
                fecha_pago=fecha_pago,
                monto_cuota=monto_cuota,
            )
            for numero_cuota, fecha_pago, monto_cuota in cuotas_data
        ]
        db.add_all(cuotas)

        if payload.tipo_cuenta == "Ahorros":
            db.add(
                Ahorro(
                    usuario_id=payload.usuario_id,
                    monto=monto_decimal,
                    fecha_ahorro=payload.fecha_prestamo,
                )
            )
        else:
            db.add(
                Aportacion(
                    usuario_id=payload.usuario_id,
                    monto=monto_decimal,
                    fecha_aportacion=payload.fecha_prestamo,
                )
            )

        db.commit()
    except Exception:
        db.rollback()
        raise

    stmt = (
        select(Prestamo)
        .options(selectinload(Prestamo.cuotas))
        .where(Prestamo.prestamo_id == prestamo.prestamo_id)
    )
    return db.execute(stmt).scalar_one()
