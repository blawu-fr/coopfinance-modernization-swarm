"""Characterization tests for legacy member finance and admin routes."""

from __future__ import annotations

from werkzeug.security import check_password_hash

from tests.legacy.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    SEEDED_AHORRO_MONTO,
    SEEDED_APORTACION_MONTO,
    SEEDED_PRESTAMO_FECHA,
    SEEDED_PRESTAMO_MONTO,
    SEEDED_PRESTAMO_PRIMER_PAGO,
    SEEDED_PRESTAMO_TIPO_CUENTA,
    SOCIO_EMAIL,
    SOCIO_PASSWORD,
    SOCIO_USER_ID,
    login_as,
)


def test_admin_requires_authentication(client) -> None:
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_non_admin_redirected_from_admin_with_flash(client) -> None:
    login_as(client, SOCIO_EMAIL, SOCIO_PASSWORD)

    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/finanzas")

    followed = client.get("/finanzas")
    assert followed.status_code == 200
    assert (
        "No tienes permisos de administrador para acceder a esta página."
        in followed.get_data(as_text=True)
    )


def test_admin_renders_users_and_loans(client) -> None:
    login_as(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    response = client.get("/admin")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert ADMIN_EMAIL in body
    assert SOCIO_EMAIL in body
    assert "Admin Test" in body
    assert "Socio Test" in body
    assert str(SEEDED_PRESTAMO_MONTO) in body
    assert SEEDED_PRESTAMO_TIPO_CUENTA in body


def test_admin_create_user_persists_record(client, legacy_db) -> None:
    login_as(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    response = client.post(
        "/admin/create",
        data={
            "username": "creado@coopfinance.do",
            "password": "CreatedPass123!",
            "nombre": "Usuario Creado",
            "edad": "40",
            "direccion": "Av. Independencia 88",
            "telefono": "809-555-0200",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin")

    cursor = legacy_db.connection.cursor()
    cursor.execute(
        """
        SELECT email, contrasena, nombre, edad, direccion, telefono
        FROM usuarios
        WHERE email = %s
        """,
        ("creado@coopfinance.do",),
    )
    row = cursor.fetchone()
    assert row is not None
    assert row[0] == "creado@coopfinance.do"
    assert check_password_hash(row[1], "CreatedPass123!")
    assert row[2:] == ("Usuario Creado", 40, "Av. Independencia 88", "809-555-0200")


def test_admin_edit_user_updates_db(client, legacy_db) -> None:
    login_as(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    response = client.post(
        f"/admin/edit/{SOCIO_USER_ID}",
        data={
            "username": "socio.actualizado@coopfinance.do",
            "nombre": "Socio Actualizado",
            "edad": "29",
            "direccion": "Calle Sol 99",
            "telefono": "809-999-9999",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin")

    cursor = legacy_db.connection.cursor()
    cursor.execute(
        """
        SELECT email, nombre, edad, direccion, telefono
        FROM usuarios
        WHERE usuario_id = %s
        """,
        (SOCIO_USER_ID,),
    )
    row = cursor.fetchone()
    assert row == (
        "socio.actualizado@coopfinance.do",
        "Socio Actualizado",
        29,
        "Calle Sol 99",
        "809-999-9999",
    )


def test_admin_add_prestamo_credits_ahorros(client, legacy_db) -> None:
    login_as(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    response = client.post(
        "/admin/add_prestamo",
        data={
            "usuario_id": str(SOCIO_USER_ID),
            "monto": "5000",
            "tasa_interes": "10",
            "plazo": "6",
            "fecha_prestamo": "2025-03-01",
            "fecha_pago_prestamo": "2025-04-01",
            "tipo_cuenta": "Ahorros",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin")

    cursor = legacy_db.connection.cursor()
    cursor.execute(
        """
        SELECT prestamo_id, monto, plazo, tipo_cuenta
        FROM prestamos
        WHERE usuario_id = %s AND fecha_prestamo = %s
        """,
        (SOCIO_USER_ID, "2025-03-01"),
    )
    loan = cursor.fetchone()
    assert loan is not None
    prestamo_id, monto, plazo, tipo_cuenta = loan
    assert monto == 5000.0
    assert plazo == 6
    assert tipo_cuenta == "Ahorros"

    cursor.execute(
        "SELECT COUNT(*) FROM prestamos_cuotas WHERE prestamo_id = %s",
        (prestamo_id,),
    )
    assert cursor.fetchone()[0] == 6

    cursor.execute(
        "SELECT COUNT(*), SUM(monto) FROM ahorros WHERE usuario_id = %s",
        (SOCIO_USER_ID,),
    )
    ahorros_count, ahorros_sum = cursor.fetchone()
    assert ahorros_count == 2
    assert ahorros_sum == SEEDED_AHORRO_MONTO + 5000.0


def test_admin_add_prestamo_credits_aportaciones(client, legacy_db) -> None:
    login_as(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    response = client.post(
        "/admin/add_prestamo",
        data={
            "usuario_id": str(SOCIO_USER_ID),
            "monto": "3000",
            "tasa_interes": "8",
            "plazo": "4",
            "fecha_prestamo": "2025-04-01",
            "fecha_pago_prestamo": "2025-05-01",
            "tipo_cuenta": "Aportaciones",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin")

    cursor = legacy_db.connection.cursor()
    cursor.execute(
        """
        SELECT prestamo_id, monto, plazo, tipo_cuenta
        FROM prestamos
        WHERE usuario_id = %s AND fecha_prestamo = %s
        """,
        (SOCIO_USER_ID, "2025-04-01"),
    )
    loan = cursor.fetchone()
    assert loan is not None
    prestamo_id, monto, plazo, tipo_cuenta = loan
    assert monto == 3000.0
    assert plazo == 4
    assert tipo_cuenta == "Aportaciones"

    cursor.execute(
        "SELECT COUNT(*) FROM prestamos_cuotas WHERE prestamo_id = %s",
        (prestamo_id,),
    )
    assert cursor.fetchone()[0] == 4

    cursor.execute(
        "SELECT COUNT(*), SUM(monto) FROM aportaciones WHERE usuario_id = %s",
        (SOCIO_USER_ID,),
    )
    aportaciones_count, aportaciones_sum = cursor.fetchone()
    assert aportaciones_count == 2
    assert aportaciones_sum == SEEDED_APORTACION_MONTO + 3000.0


def test_admin_add_prestamo_rejects_non_numeric_monto(client, legacy_db) -> None:
    login_as(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    response = client.post(
        "/admin/add_prestamo",
        data={
            "usuario_id": str(SOCIO_USER_ID),
            "monto": "abc",
            "tasa_interes": "10",
            "plazo": "6",
            "fecha_prestamo": "2025-03-01",
            "fecha_pago_prestamo": "2025-04-01",
            "tipo_cuenta": "Ahorros",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert (
        "El monto, la tasa de interés y el plazo deben ser números válidos."
        in response.get_data(as_text=True)
    )

    cursor = legacy_db.connection.cursor()
    cursor.execute("SELECT COUNT(*) FROM prestamos")
    assert cursor.fetchone()[0] == 1


def test_member_finance_views_render_seeded_records(client) -> None:
    login_as(client, SOCIO_EMAIL, SOCIO_PASSWORD)

    finanzas = client.get("/finanzas")
    assert finanzas.status_code == 200
    finanzas_body = finanzas.get_data(as_text=True)
    assert str(SEEDED_AHORRO_MONTO) in finanzas_body
    assert str(SEEDED_APORTACION_MONTO) in finanzas_body
    assert str(SEEDED_PRESTAMO_MONTO) in finanzas_body
    assert SEEDED_PRESTAMO_FECHA in finanzas_body
    assert SEEDED_PRESTAMO_PRIMER_PAGO in finanzas_body
    assert "888.49" in finanzas_body

    ahorros = client.get("/ahorros")
    assert ahorros.status_code == 200
    ahorros_body = ahorros.get_data(as_text=True)
    assert str(SEEDED_AHORRO_MONTO) in ahorros_body
    assert "2025-01-10" in ahorros_body

    aportaciones = client.get("/aportaciones")
    assert aportaciones.status_code == 200
    aportaciones_body = aportaciones.get_data(as_text=True)
    assert str(SEEDED_APORTACION_MONTO) in aportaciones_body
    assert "2025-01-15" in aportaciones_body

    prestamos = client.get("/prestamos")
    assert prestamos.status_code == 200
    prestamos_body = prestamos.get_data(as_text=True)
    assert str(SEEDED_PRESTAMO_MONTO) in prestamos_body
    assert SEEDED_PRESTAMO_TIPO_CUENTA in prestamos_body
    assert SEEDED_PRESTAMO_FECHA in prestamos_body
