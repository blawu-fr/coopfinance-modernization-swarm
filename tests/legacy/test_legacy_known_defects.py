"""Strict xfail tests documenting verified bugs in the unmodified legacy app."""

from __future__ import annotations

import pytest

from models.entities.User import User
from models.ModelPrestamo import ModelPrestamo
from models.ModelUser import ModelUser
from tests.legacy.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    ADMIN_USER_ID,
    SOCIO_USER_ID,
    login_as,
)


def _insert_parent_loan(legacy_db, fecha_pago_prestamo: str) -> int:
    cursor = legacy_db.connection.cursor()
    cursor.execute(
        """
        INSERT INTO prestamos (
            usuario_id, monto, tasa_interes, plazo,
            fecha_prestamo, fecha_pago_prestamo, tipo_cuenta
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (SOCIO_USER_ID, 12000.0, 12.0, 12, "2025-01-01", fecha_pago_prestamo, "Ahorros"),
    )
    legacy_db.connection.commit()
    assert cursor.lastrowid is not None
    return cursor.lastrowid


@pytest.mark.xfail(
    strict=True,
    reason="SEC-01: ModelUser.login interpolates username with .format(), allowing SQLi",
)
def test_sec01_login_rejects_sql_injection(legacy_db) -> None:
    payload_user = User(0, "' OR '1'='1' --", "wrong-password", None)
    result = ModelUser.login(legacy_db, payload_user)
    assert result is None


@pytest.mark.xfail(
    strict=True,
    reason="SEC-02: GET /admin/delete/<id> mutates state and deletes user rows",
)
def test_sec02_get_delete_user_must_not_delete(client, legacy_db) -> None:
    login_as(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    client.get(f"/admin/delete/{SOCIO_USER_ID}", follow_redirects=False)

    cursor = legacy_db.connection.cursor()
    cursor.execute(
        "SELECT usuario_id FROM usuarios WHERE usuario_id = %s",
        (SOCIO_USER_ID,),
    )
    assert cursor.fetchone() is not None


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG-01a: legacy formula (monto * tasa_interes * plazo) / plazo yields "
        "144000.00 instead of French monthly amortization 1066.19"
    ),
)
def test_bug01a_french_monthly_amortization(legacy_db) -> None:
    prestamo_id = _insert_parent_loan(legacy_db, "2025-02-01")
    ModelPrestamo.insert_prestamo_cuotas(
        legacy_db,
        prestamo_id=prestamo_id,
        monto=12000.0,
        plazo=12,
        fecha_inicio_pago="2025-02-01",
        tasa_interes=12.0,
    )

    cuotas = ModelPrestamo.get_cuotas_by_prestamo_id(legacy_db, prestamo_id)
    assert len(cuotas) == 12
    assert round(cuotas[0]["monto_cuota"], 2) == 1066.19


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG-01b: legacy timedelta(days=31) skips February and puts installment #2 "
        "on 2025-03-03 instead of 2025-02-28"
    ),
)
def test_bug01b_calendar_month_clamping(legacy_db) -> None:
    prestamo_id = _insert_parent_loan(legacy_db, "2025-01-31")
    ModelPrestamo.insert_prestamo_cuotas(
        legacy_db,
        prestamo_id=prestamo_id,
        monto=12000.0,
        plazo=12,
        fecha_inicio_pago="2025-01-31",
        tasa_interes=12.0,
    )

    cuotas = ModelPrestamo.get_cuotas_by_prestamo_id(legacy_db, prestamo_id)
    assert len(cuotas) == 12
    assert cuotas[1]["fecha_pago"] == "2025-02-28"


@pytest.mark.xfail(
    strict=True,
    reason="SEC-03: ModelUser.get_all_users omits id_rol and sets user.id_rol to None",
)
def test_sec03_get_all_users_preserves_id_rol(legacy_db) -> None:
    users = ModelUser.get_all_users(legacy_db)
    admin = next(u for u in users if u.id == ADMIN_USER_ID)
    assert admin.id_rol == 1
