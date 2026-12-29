"""Contract tests for member-scoped finance API routes."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.auth import create_access_token, hash_password
from backend.app.models import Ahorro, Aportacion, Prestamo, PrestamoCuota, Usuario
from tests.backend.conftest import MEMBER_SAMPLE_CONTRIBUTIONS, MEMBER_SAMPLE_SAVINGS


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/finances/summary",
        "/api/v1/finances/savings",
        "/api/v1/finances/contributions",
        "/api/v1/finances/loans",
    ],
)
def test_finances_routes_require_authentication(
    client: TestClient,
    path: str,
) -> None:
    """Unauthenticated requests to /api/v1/finances/* return HTTP 401."""
    response = client.get(path)
    assert response.status_code == 401


def test_finance_summary_returns_exact_totals_counts_and_next_payment(
    client: TestClient,
    db_session: Session,
    member_user: Usuario,
    member_headers: dict[str, str],
) -> None:
    """GET /api/v1/finances/summary aggregates exact member balances and next date."""
    today = date.today()
    past_due = today - timedelta(days=15)
    next_due = today + timedelta(days=10)
    later_due = today + timedelta(days=40)

    prestamo = Prestamo(
        usuario_id=member_user.usuario_id,
        monto=Decimal("6000.00"),
        tasa_interes=Decimal("10.0000"),
        plazo=3,
        fecha_prestamo=today - timedelta(days=45),
        fecha_pago_prestamo=past_due,
        tipo_cuenta="Ahorros",
    )
    db_session.add(prestamo)
    db_session.flush()
    db_session.add_all(
        [
            PrestamoCuota(
                prestamo_id=prestamo.prestamo_id,
                numero_cuota=1,
                fecha_pago=past_due,
                monto_cuota=Decimal("2000.00"),
            ),
            PrestamoCuota(
                prestamo_id=prestamo.prestamo_id,
                numero_cuota=2,
                fecha_pago=next_due,
                monto_cuota=Decimal("2000.00"),
            ),
            PrestamoCuota(
                prestamo_id=prestamo.prestamo_id,
                numero_cuota=3,
                fecha_pago=later_due,
                monto_cuota=Decimal("2000.00"),
            ),
        ]
    )
    db_session.commit()

    response = client.get("/api/v1/finances/summary", headers=member_headers)
    assert response.status_code == 200
    body = response.json()

    expected_savings = float(sum(m for m, _ in MEMBER_SAMPLE_SAVINGS))
    expected_contributions = float(sum(m for m, _ in MEMBER_SAMPLE_CONTRIBUTIONS))

    assert body["total_ahorros"] == pytest.approx(expected_savings)
    assert body["cantidad_ahorros"] == len(MEMBER_SAMPLE_SAVINGS)
    assert body["total_aportaciones"] == pytest.approx(expected_contributions)
    assert body["cantidad_aportaciones"] == len(MEMBER_SAMPLE_CONTRIBUTIONS)
    assert body["total_prestamos"] == pytest.approx(6000.0)
    assert body["cantidad_prestamos"] == 1
    assert body["proximo_pago"] == next_due.isoformat()


def test_finance_summary_empty_member_returns_zeros_and_null_next_payment(
    client: TestClient,
    db_session: Session,
) -> None:
    """A new member with no financial records receives zeros and null proximo_pago."""
    fresh_user = Usuario(
        email="nuevo-sin-datos@coopfinance.do",
        contrasena=hash_password("FreshPass123!"),
        id_rol=0,
        nombre="Socio Nuevo",
        edad=24,
        direccion="Av. Churchill #5",
        telefono="809-555-3333",
    )
    db_session.add(fresh_user)
    db_session.commit()
    db_session.refresh(fresh_user)

    token = create_access_token(subject=fresh_user.usuario_id, id_rol=0)
    response = client.get(
        "/api/v1/finances/summary",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "total_ahorros": 0.0,
        "total_aportaciones": 0.0,
        "total_prestamos": 0.0,
        "proximo_pago": None,
        "cantidad_ahorros": 0,
        "cantidad_aportaciones": 0,
        "cantidad_prestamos": 0,
    }


def test_finance_listings_strictly_scoped_to_current_user(
    client: TestClient,
    db_session: Session,
    member_user: Usuario,
    member_headers: dict[str, str],
) -> None:
    """Savings, contributions, and loans endpoints must not leak other users' data."""
    other_user = Usuario(
        email="otro-socio@coopfinance.do",
        contrasena=hash_password("OtroPass123!"),
        id_rol=0,
        nombre="Otro Socio",
        edad=38,
        direccion="Calle Sol #88",
        telefono="809-555-4444",
    )
    db_session.add(other_user)
    db_session.flush()

    member_loan = Prestamo(
        usuario_id=member_user.usuario_id,
        monto=Decimal("2500.00"),
        tasa_interes=Decimal("8.0000"),
        plazo=2,
        fecha_prestamo=date(2025, 1, 1),
        fecha_pago_prestamo=date(2025, 2, 1),
        tipo_cuenta="Ahorros",
    )
    other_loan = Prestamo(
        usuario_id=other_user.usuario_id,
        monto=Decimal("99999.00"),
        tasa_interes=Decimal("15.0000"),
        plazo=12,
        fecha_prestamo=date(2025, 1, 1),
        fecha_pago_prestamo=date(2025, 2, 1),
        tipo_cuenta="Aportaciones",
    )
    db_session.add_all(
        [
            Ahorro(
                usuario_id=other_user.usuario_id,
                monto=Decimal("88888.00"),
                fecha_ahorro=date(2025, 3, 1),
            ),
            Aportacion(
                usuario_id=other_user.usuario_id,
                monto=Decimal("77777.00"),
                fecha_aportacion=date(2025, 3, 1),
            ),
            member_loan,
            other_loan,
        ]
    )
    db_session.commit()

    savings_resp = client.get("/api/v1/finances/savings", headers=member_headers)
    assert savings_resp.status_code == 200
    savings = savings_resp.json()
    assert len(savings) == len(MEMBER_SAMPLE_SAVINGS)
    assert all(row["usuario_id"] == member_user.usuario_id for row in savings)
    assert all(row["monto"] != 88888.0 for row in savings)

    contrib_resp = client.get("/api/v1/finances/contributions", headers=member_headers)
    assert contrib_resp.status_code == 200
    contributions = contrib_resp.json()
    assert len(contributions) == len(MEMBER_SAMPLE_CONTRIBUTIONS)
    assert all(row["usuario_id"] == member_user.usuario_id for row in contributions)
    assert all(row["monto"] != 77777.0 for row in contributions)

    loans_resp = client.get("/api/v1/finances/loans", headers=member_headers)
    assert loans_resp.status_code == 200
    loans = loans_resp.json()
    assert len(loans) == 1
    assert loans[0]["usuario_id"] == member_user.usuario_id
    assert loans[0]["prestamo_id"] == member_loan.prestamo_id
    assert loans[0]["monto"] == pytest.approx(2500.0)
