"""Idempotent demo seed data for local development and live walkthroughs."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth import hash_password
from backend.app.database import SessionLocal, init_db
from backend.app.models import Ahorro, Aportacion, Prestamo, Usuario
from backend.app.schemas import PrestamoCreateRequest
from backend.app.services.loan_service import create_loan_with_schedule

DEMO_ADMIN_EMAIL = "admin@coopfinance.do"
DEMO_ADMIN_PASSWORD = "AdminCoop2026!"
DEMO_MEMBER_EMAIL = "socio@coopfinance.do"
DEMO_MEMBER_PASSWORD = "SocioCoop2026!"


def seed_demo_data(db: Session) -> None:
    """Seed idempotent demo admin, member, savings, contributions, and loan records."""
    admin = db.execute(
        select(Usuario).where(Usuario.email == DEMO_ADMIN_EMAIL)
    ).scalar_one_or_none()
    if admin is None:
        admin = Usuario(
            email=DEMO_ADMIN_EMAIL,
            contrasena=hash_password(DEMO_ADMIN_PASSWORD),
            id_rol=1,
            nombre="Elena Morales (Admin)",
            edad=38,
            direccion="Av. Winston Churchill 102, Santo Domingo",
            telefono="809-555-0101",
        )
        db.add(admin)

    socio = db.execute(
        select(Usuario).where(Usuario.email == DEMO_MEMBER_EMAIL)
    ).scalar_one_or_none()
    if socio is None:
        socio = Usuario(
            email=DEMO_MEMBER_EMAIL,
            contrasena=hash_password(DEMO_MEMBER_PASSWORD),
            id_rol=0,
            nombre="Carlos Santana",
            edad=31,
            direccion="Calle El Conde 45, Zona Colonial",
            telefono="809-555-0202",
        )
        db.add(socio)

    db.commit()
    db.refresh(socio)

    today = date.today()

    has_savings = (
        db.execute(
            select(Ahorro.ahorro_id).where(Ahorro.usuario_id == socio.usuario_id).limit(1)
        ).first()
        is not None
    )
    if not has_savings:
        db.add_all(
            [
                Ahorro(
                    usuario_id=socio.usuario_id,
                    monto=Decimal("5000.00"),
                    fecha_ahorro=today - timedelta(days=60),
                ),
                Ahorro(
                    usuario_id=socio.usuario_id,
                    monto=Decimal("2500.00"),
                    fecha_ahorro=today - timedelta(days=30),
                ),
            ]
        )

    has_contributions = (
        db.execute(
            select(Aportacion.aportacion_id)
            .where(Aportacion.usuario_id == socio.usuario_id)
            .limit(1)
        ).first()
        is not None
    )
    if not has_contributions:
        db.add_all(
            [
                Aportacion(
                    usuario_id=socio.usuario_id,
                    monto=Decimal("3000.00"),
                    fecha_aportacion=today - timedelta(days=60),
                ),
                Aportacion(
                    usuario_id=socio.usuario_id,
                    monto=Decimal("1500.00"),
                    fecha_aportacion=today - timedelta(days=30),
                ),
            ]
        )

    db.commit()

    has_loans = (
        db.execute(
            select(Prestamo.prestamo_id)
            .where(Prestamo.usuario_id == socio.usuario_id)
            .limit(1)
        ).first()
        is not None
    )
    if not has_loans:
        create_loan_with_schedule(
            db,
            PrestamoCreateRequest(
                usuario_id=socio.usuario_id,
                monto=12000.0,
                tasa_interes=12.0,
                plazo=12,
                fecha_prestamo=today,
                fecha_pago_prestamo=today + timedelta(days=1),
                tipo_cuenta="Ahorros",
            ),
        )


def main() -> None:
    """Initialize schema and populate demo data from the CLI."""
    init_db()
    with SessionLocal() as db:
        seed_demo_data(db)


if __name__ == "__main__":
    main()
