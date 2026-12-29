"""Contract tests for admin RBAC, user CRUD, loan math, atomicity, and reminders."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.auth import hash_password
from backend.app.models import Ahorro, Aportacion, Prestamo, PrestamoCuota, Usuario
from backend.app.services import loan_service


@pytest.mark.parametrize(
    ("method", "path", "json_body"),
    [
        ("GET", "/api/v1/admin/users", None),
        (
            "POST",
            "/api/v1/admin/users",
            {
                "email": "blocked@coopfinance.do",
                "password": "Password123!",
                "nombre": "Blocked",
                "edad": 25,
                "direccion": "Calle 1",
                "telefono": "809-000-0000",
                "id_rol": 0,
            },
        ),
        (
            "PUT",
            "/api/v1/admin/users/1",
            {
                "email": "blocked@coopfinance.do",
                "nombre": "Blocked",
                "edad": 25,
                "direccion": "Calle 1",
                "telefono": "809-000-0000",
            },
        ),
        ("DELETE", "/api/v1/admin/users/1", None),
        (
            "POST",
            "/api/v1/admin/loans",
            {
                "usuario_id": 1,
                "monto": 1000.0,
                "tasa_interes": 10.0,
                "plazo": 6,
                "fecha_prestamo": "2025-01-01",
                "fecha_pago_prestamo": "2025-02-01",
                "tipo_cuenta": "Ahorros",
            },
        ),
        ("GET", "/api/v1/admin/reminders/due-tomorrow", None),
        ("POST", "/api/v1/admin/reminders/send", {"reference_date": "2025-01-01"}),
    ],
)
def test_non_admin_forbidden_on_admin_endpoints(
    client: TestClient,
    member_headers: dict[str, str],
    method: str,
    path: str,
    json_body: dict[str, Any] | None,
) -> None:
    """Members (id_rol=0) must receive HTTP 403 on all /api/v1/admin/* endpoints."""
    response = client.request(method, path, headers=member_headers, json=json_body)
    assert response.status_code == 403


def test_admin_list_users_returns_roles_and_eager_loaded_loans(
    client: TestClient,
    db_session: Session,
    admin_user: Usuario,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """GET /api/v1/admin/users includes id_rol and eager-loaded prestamos/cuotas."""
    loan = Prestamo(
        usuario_id=member_user.usuario_id,
        monto=Decimal("5000.00"),
        tasa_interes=Decimal("12.0000"),
        plazo=2,
        fecha_prestamo=date(2025, 1, 1),
        fecha_pago_prestamo=date(2025, 2, 1),
        tipo_cuenta="Ahorros",
    )
    db_session.add(loan)
    db_session.flush()
    db_session.add(
        PrestamoCuota(
            prestamo_id=loan.prestamo_id,
            numero_cuota=1,
            fecha_pago=date(2025, 2, 1),
            monto_cuota=Decimal("2500.00"),
        )
    )
    db_session.commit()

    response = client.get("/api/v1/admin/users", headers=admin_headers)
    assert response.status_code == 200
    users_by_id = {user["usuario_id"]: user for user in response.json()}

    assert users_by_id[admin_user.usuario_id]["id_rol"] == 1
    assert users_by_id[member_user.usuario_id]["id_rol"] == 0
    member_loans = users_by_id[member_user.usuario_id]["prestamos"]
    assert len(member_loans) == 1
    assert member_loans[0]["prestamo_id"] == loan.prestamo_id
    assert len(member_loans[0]["cuotas"]) == 1


def test_admin_create_user_success(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    """POST /api/v1/admin/users creates a new user account and returns HTTP 201."""
    response = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "email": "creado-admin@coopfinance.do",
            "password": "StrongPassword123!",
            "nombre": "Carlos Gómez",
            "edad": 40,
            "direccion": "Av. 27 de Febrero #20",
            "telefono": "809-555-5555",
            "id_rol": 0,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "creado-admin@coopfinance.do"
    assert body["id_rol"] == 0
    assert "contrasena" not in body


def test_admin_create_user_duplicate_email_returns_409(
    client: TestClient,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """POST /api/v1/admin/users with a duplicate email must return HTTP 409."""
    response = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "email": member_user.email,
            "password": "StrongPassword123!",
            "nombre": "Duplicado Admin",
            "edad": 35,
            "direccion": "Av. Independencia #9",
            "telefono": "809-555-6666",
            "id_rol": 0,
        },
    )
    assert response.status_code == 409


def test_admin_update_user_and_404_for_missing(
    client: TestClient,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """PUT /api/v1/admin/users/{id} updates profile (200) and returns 404 if missing."""
    update_resp = client.put(
        f"/api/v1/admin/users/{member_user.usuario_id}",
        headers=admin_headers,
        json={
            "email": "socio-actualizado@coopfinance.do",
            "nombre": "Socio Editado",
            "edad": 31,
            "direccion": "Calle Nueva #77",
            "telefono": "809-555-7777",
            "id_rol": 0,
        },
    )
    assert update_resp.status_code == 200
    body = update_resp.json()
    assert body["email"] == "socio-actualizado@coopfinance.do"
    assert body["nombre"] == "Socio Editado"
    assert body["edad"] == 31

    missing_resp = client.put(
        "/api/v1/admin/users/999999",
        headers=admin_headers,
        json={
            "email": "nadie@coopfinance.do",
            "nombre": "Nadie",
            "edad": 30,
            "direccion": "N/A",
            "telefono": "809-000-0000",
        },
    )
    assert missing_resp.status_code == 404


def test_admin_delete_user_cascades_and_404_for_missing(
    client: TestClient,
    db_session: Session,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """DELETE /api/v1/admin/users/{id} returns 204, cascades records, 404 if absent."""
    loan = Prestamo(
        usuario_id=member_user.usuario_id,
        monto=Decimal("4000.00"),
        tasa_interes=Decimal("10.0000"),
        plazo=2,
        fecha_prestamo=date(2025, 1, 1),
        fecha_pago_prestamo=date(2025, 2, 1),
        tipo_cuenta="Ahorros",
    )
    db_session.add(loan)
    db_session.flush()
    db_session.add(
        PrestamoCuota(
            prestamo_id=loan.prestamo_id,
            numero_cuota=1,
            fecha_pago=date(2025, 2, 1),
            monto_cuota=Decimal("2000.00"),
        )
    )
    db_session.commit()
    target_id = member_user.usuario_id
    target_loan_id = loan.prestamo_id

    delete_resp = client.delete(
        f"/api/v1/admin/users/{target_id}",
        headers=admin_headers,
    )
    assert delete_resp.status_code == 204

    db_session.expire_all()
    assert db_session.get(Usuario, target_id) is None
    assert (
        db_session.scalar(
            select(func.count(Ahorro.ahorro_id)).where(Ahorro.usuario_id == target_id)
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count(Aportacion.aportacion_id)).where(
                Aportacion.usuario_id == target_id
            )
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count(Prestamo.prestamo_id)).where(
                Prestamo.usuario_id == target_id
            )
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count(PrestamoCuota.cuota_id)).where(
                PrestamoCuota.prestamo_id == target_loan_id
            )
        )
        == 0
    )

    missing_resp = client.delete("/api/v1/admin/users/999999", headers=admin_headers)
    assert missing_resp.status_code == 404


def test_create_loan_credits_ahorros_and_aportaciones(
    client: TestClient,
    db_session: Session,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """POST /api/v1/admin/loans creates plazo cuotas and credits the target account."""
    savings_before = db_session.scalar(
        select(func.coalesce(func.sum(Ahorro.monto), 0)).where(
            Ahorro.usuario_id == member_user.usuario_id
        )
    )
    contrib_before = db_session.scalar(
        select(func.coalesce(func.sum(Aportacion.monto), 0)).where(
            Aportacion.usuario_id == member_user.usuario_id
        )
    )

    ahorros_resp = client.post(
        "/api/v1/admin/loans",
        headers=admin_headers,
        json={
            "usuario_id": member_user.usuario_id,
            "monto": 3000.0,
            "tasa_interes": 10.0,
            "plazo": 6,
            "fecha_prestamo": "2025-01-05",
            "fecha_pago_prestamo": "2025-02-05",
            "tipo_cuenta": "Ahorros",
        },
    )
    assert ahorros_resp.status_code == 201
    assert len(ahorros_resp.json()["cuotas"]) == 6

    aport_resp = client.post(
        "/api/v1/admin/loans",
        headers=admin_headers,
        json={
            "usuario_id": member_user.usuario_id,
            "monto": 2000.0,
            "tasa_interes": 8.0,
            "plazo": 4,
            "fecha_prestamo": "2025-01-06",
            "fecha_pago_prestamo": "2025-02-06",
            "tipo_cuenta": "Aportaciones",
        },
    )
    assert aport_resp.status_code == 201
    assert len(aport_resp.json()["cuotas"]) == 4

    db_session.expire_all()
    savings_after = db_session.scalar(
        select(func.coalesce(func.sum(Ahorro.monto), 0)).where(
            Ahorro.usuario_id == member_user.usuario_id
        )
    )
    contrib_after = db_session.scalar(
        select(func.coalesce(func.sum(Aportacion.monto), 0)).where(
            Aportacion.usuario_id == member_user.usuario_id
        )
    )
    assert Decimal(str(savings_after)) - Decimal(str(savings_before)) == Decimal(
        "3000.00"
    )
    assert Decimal(str(contrib_after)) - Decimal(str(contrib_before)) == Decimal(
        "2000.00"
    )


def test_french_monthly_amortization_12pct(
    client: TestClient,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """$12,000 at 12% APR over 12 months must yield French cuota == 1066.19."""
    response = client.post(
        "/api/v1/admin/loans",
        headers=admin_headers,
        json={
            "usuario_id": member_user.usuario_id,
            "monto": 12000.0,
            "tasa_interes": 12.0,
            "plazo": 12,
            "fecha_prestamo": "2025-01-01",
            "fecha_pago_prestamo": "2025-02-01",
            "tipo_cuenta": "Ahorros",
        },
    )
    assert response.status_code == 201
    cuotas = response.json()["cuotas"]
    assert len(cuotas) == 12
    assert cuotas[0]["monto_cuota"] == 1066.19
    assert all(cuota["monto_cuota"] == 1066.19 for cuota in cuotas[:-1])
    assert abs(cuotas[-1]["monto_cuota"] - 1066.19) <= 0.10


def test_french_monthly_amortization_zero_apr(
    client: TestClient,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """$12,000 at 0% APR over 12 months must yield equal principal cuota == 1000.0."""
    response = client.post(
        "/api/v1/admin/loans",
        headers=admin_headers,
        json={
            "usuario_id": member_user.usuario_id,
            "monto": 12000.0,
            "tasa_interes": 0.0,
            "plazo": 12,
            "fecha_prestamo": "2025-01-01",
            "fecha_pago_prestamo": "2025-02-01",
            "tipo_cuenta": "Ahorros",
        },
    )
    assert response.status_code == 201
    cuotas = response.json()["cuotas"]
    assert len(cuotas) == 12
    assert cuotas[0]["monto_cuota"] == 1000.0
    assert all(cuota["monto_cuota"] == 1000.0 for cuota in cuotas)


def test_calendar_month_date_clamping(
    client: TestClient,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """Installments must clamp to month-end dates across standard and leap years."""
    resp_2025 = client.post(
        "/api/v1/admin/loans",
        headers=admin_headers,
        json={
            "usuario_id": member_user.usuario_id,
            "monto": 1200.0,
            "tasa_interes": 10.0,
            "plazo": 12,
            "fecha_prestamo": "2025-01-01",
            "fecha_pago_prestamo": "2025-01-31",
            "tipo_cuenta": "Ahorros",
        },
    )
    assert resp_2025.status_code == 201
    dates_2025 = {c["numero_cuota"]: c["fecha_pago"] for c in resp_2025.json()["cuotas"]}
    assert dates_2025[1] == "2025-01-31"
    assert dates_2025[2] == "2025-02-28"
    assert dates_2025[3] == "2025-03-31"
    assert dates_2025[12] == "2025-12-31"

    resp_2024 = client.post(
        "/api/v1/admin/loans",
        headers=admin_headers,
        json={
            "usuario_id": member_user.usuario_id,
            "monto": 300.0,
            "tasa_interes": 10.0,
            "plazo": 3,
            "fecha_prestamo": "2024-01-01",
            "fecha_pago_prestamo": "2024-01-31",
            "tipo_cuenta": "Ahorros",
        },
    )
    assert resp_2024.status_code == 201
    dates_2024 = {c["numero_cuota"]: c["fecha_pago"] for c in resp_2024.json()["cuotas"]}
    assert dates_2024[1] == "2024-01-31"
    assert dates_2024[2] == "2024-02-29"
    assert dates_2024[3] == "2024-03-31"


def test_loan_creation_atomic_rollback(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failure inside schedule generation must roll back loan, cuotas, and deposit."""
    target_user = Usuario(
        email="rollback-target@coopfinance.do",
        contrasena=hash_password("RollbackPass123!"),
        id_rol=0,
        nombre="Target Rollback",
        edad=33,
        direccion="Calle Atomica #1",
        telefono="809-555-8888",
    )
    db_session.add(target_user)
    db_session.commit()
    db_session.refresh(target_user)

    def _boom(*_args: Any, **_kwargs: Any) -> list[tuple[int, date, Decimal]]:
        raise RuntimeError("boom")

    monkeypatch.setattr(loan_service, "generate_schedule", _boom)

    response = client.post(
        "/api/v1/admin/loans",
        headers=admin_headers,
        json={
            "usuario_id": target_user.usuario_id,
            "monto": 5000.0,
            "tasa_interes": 12.0,
            "plazo": 6,
            "fecha_prestamo": "2025-03-01",
            "fecha_pago_prestamo": "2025-04-01",
            "tipo_cuenta": "Ahorros",
        },
    )
    assert response.status_code == 500

    db_session.expire_all()
    assert db_session.scalar(select(func.count(Prestamo.prestamo_id))) == 0
    assert db_session.scalar(select(func.count(PrestamoCuota.cuota_id))) == 0
    assert (
        db_session.scalar(
            select(func.count(Ahorro.ahorro_id)).where(
                Ahorro.usuario_id == target_user.usuario_id
            )
        )
        == 0
    )


def test_reminders_due_tomorrow_and_simulated_send(
    client: TestClient,
    db_session: Session,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """Preview and simulated send return only installments due reference_date + 1."""
    ref_date = date(2025, 6, 15)
    due_tomorrow = ref_date + timedelta(days=1)

    loan = Prestamo(
        usuario_id=member_user.usuario_id,
        monto=Decimal("3000.00"),
        tasa_interes=Decimal("10.0000"),
        plazo=3,
        fecha_prestamo=date(2025, 5, 1),
        fecha_pago_prestamo=ref_date,
        tipo_cuenta="Aportaciones",
    )
    db_session.add(loan)
    db_session.flush()
    db_session.add_all(
        [
            PrestamoCuota(
                prestamo_id=loan.prestamo_id,
                numero_cuota=1,
                fecha_pago=ref_date,
                monto_cuota=Decimal("1000.00"),
            ),
            PrestamoCuota(
                prestamo_id=loan.prestamo_id,
                numero_cuota=2,
                fecha_pago=due_tomorrow,
                monto_cuota=Decimal("1050.25"),
            ),
            PrestamoCuota(
                prestamo_id=loan.prestamo_id,
                numero_cuota=3,
                fecha_pago=ref_date + timedelta(days=2),
                monto_cuota=Decimal("1000.00"),
            ),
        ]
    )
    db_session.commit()

    preview_resp = client.get(
        "/api/v1/admin/reminders/due-tomorrow",
        params={"reference_date": ref_date.isoformat()},
        headers=admin_headers,
    )
    assert preview_resp.status_code == 200
    preview = preview_resp.json()
    assert len(preview) == 1
    assert preview[0]["numero_cuota"] == 2
    assert preview[0]["usuario_id"] == member_user.usuario_id
    assert preview[0]["email"] == member_user.email
    assert preview[0]["fecha_pago"] == due_tomorrow.isoformat()
    assert preview[0]["monto_cuota"] == pytest.approx(1050.25)
    assert preview[0]["tipo_cuenta"] == "Aportaciones"

    send_resp = client.post(
        "/api/v1/admin/reminders/send",
        headers=admin_headers,
        json={"reference_date": ref_date.isoformat()},
    )
    assert send_resp.status_code == 200
    sent_body = send_resp.json()
    assert sent_body["mode"] == "simulated"
    assert sent_body["sent_count"] == 1
    assert sent_body["skipped_count"] == 0
    assert sent_body["reference_date"] == ref_date.isoformat()
    assert len(sent_body["recipients"]) == 1
    assert sent_body["recipients"][0]["cuota_id"] == preview[0]["cuota_id"]
