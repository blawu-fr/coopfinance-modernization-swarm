"""Characterization tests for legacy Flask authentication routes."""

from __future__ import annotations

import pytest
from werkzeug.security import check_password_hash

from tests.legacy.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    SOCIO_EMAIL,
    SOCIO_PASSWORD,
    login_as,
)


def test_root_redirects_to_login(client) -> None:
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_admin_login_redirects_to_admin(client) -> None:
    response = login_as(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin")


def test_member_login_redirects_to_finanzas(client) -> None:
    response = login_as(client, SOCIO_EMAIL, SOCIO_PASSWORD)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/finanzas")


def test_login_wrong_password_flashes_error(client) -> None:
    response = login_as(client, SOCIO_EMAIL, "WrongPassword!")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Contraseña inválida..." in body
    assert "Please sign in" in body


def test_login_unknown_user_flashes_error(client) -> None:
    response = login_as(client, "nobody@coopfinance.do", "AnyPass123!")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Usuario no encontrado..." in body
    assert "Please sign in" in body


@pytest.mark.parametrize(
    ("missing_field", "expected_message"),
    [
        ("username", "El nombre de usuario es requerido."),
        ("password", "La contraseña es requerida."),
        ("nombre", "El nombre es requerido."),
        ("edad", "La edad es requerida."),
        ("direccion", "La dirección es requerida."),
        ("telefono", "El teléfono es requerido."),
    ],
)
def test_register_validates_required_fields(
    client, missing_field: str, expected_message: str
) -> None:
    payload = {
        "username": "nuevo@coopfinance.do",
        "password": "NewUserPass123!",
        "nombre": "Nuevo Socio",
        "edad": "30",
        "direccion": "Av. Libertad 10",
        "telefono": "809-555-0100",
    }
    payload[missing_field] = ""

    response = client.post("/register", data=payload, follow_redirects=False)
    assert response.status_code == 200
    assert expected_message in response.get_data(as_text=True)


def test_register_creates_user_with_hashed_password(client, legacy_db) -> None:
    raw_password = "NewUserPass123!"
    payload = {
        "username": "nuevo@coopfinance.do",
        "password": raw_password,
        "nombre": "Nuevo Socio",
        "edad": "30",
        "direccion": "Av. Libertad 10",
        "telefono": "809-555-0100",
    }

    response = client.post("/register", data=payload, follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")

    cursor = legacy_db.connection.cursor()
    cursor.execute(
        """
        SELECT email, contrasena, id_rol, nombre, edad, direccion, telefono
        FROM usuarios
        WHERE email = %s
        """,
        ("nuevo@coopfinance.do",),
    )
    row = cursor.fetchone()
    assert row is not None
    email, stored_hash, id_rol, nombre, edad, direccion, telefono = row
    assert email == "nuevo@coopfinance.do"
    assert stored_hash != raw_password
    assert check_password_hash(stored_hash, raw_password)
    assert id_rol == 0
    assert nombre == "Nuevo Socio"
    assert edad == 30
    assert direccion == "Av. Libertad 10"
    assert telefono == "809-555-0100"


def test_logout_clears_session_and_redirects_to_login(client) -> None:
    login_response = login_as(client, SOCIO_EMAIL, SOCIO_PASSWORD)
    assert login_response.status_code == 302

    with client.session_transaction() as sess:
        assert "_user_id" in sess

    logout_response = client.get("/logout", follow_redirects=False)
    assert logout_response.status_code == 302
    assert logout_response.headers["Location"].endswith("/login")

    with client.session_transaction() as sess:
        assert "_user_id" not in sess

    finanzas_after_logout = client.get("/finanzas", follow_redirects=False)
    assert finanzas_after_logout.status_code == 302
    assert finanzas_after_logout.headers["Location"].endswith("/login")
