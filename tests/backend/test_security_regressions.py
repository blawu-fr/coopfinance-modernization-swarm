"""Adversarial security regression tests for auth and admin endpoints."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.models import Usuario
from tests.backend.conftest import ADMIN_EMAIL, ADMIN_PASSWORD

FORBIDDEN_SECRET_KEYS = {"contrasena", "password"}


def _assert_no_secret_keys(payload: Any, path: str = "$") -> None:
    if isinstance(payload, dict):
        for key, value in payload.items():
            assert str(key).lower() not in FORBIDDEN_SECRET_KEYS, (
                f"Unexpected secret key {key!r} at {path}"
            )
            _assert_no_secret_keys(value, f"{path}.{key}")
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            _assert_no_secret_keys(item, f"{path}[{idx}]")


def test_login_sql_injection_payload_rejected(
    client: TestClient,
    admin_user: Usuario,
) -> None:
    """SQL injection attempt in login email must never authenticate (401 or 422)."""
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@coopfinance.do' OR '1'='1' --",
            "password": "anything",
        },
    )
    assert response.status_code in (401, 422)
    assert "access_token" not in response.text
    assert admin_user.email == ADMIN_EMAIL


def test_get_admin_user_detail_does_not_delete(
    client: TestClient,
    db_session: Session,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """GET /api/v1/admin/users/{id} must return 405 and leave the user intact."""
    response = client.get(
        f"/api/v1/admin/users/{member_user.usuario_id}",
        headers=admin_headers,
    )
    assert response.status_code == 405

    db_session.expire_all()
    assert db_session.get(Usuario, member_user.usuario_id) is not None


def test_admin_cannot_delete_self(
    client: TestClient,
    db_session: Session,
    admin_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """Admin deleting their own account must return HTTP 400 and keep the row."""
    response = client.delete(
        f"/api/v1/admin/users/{admin_user.usuario_id}",
        headers=admin_headers,
    )
    assert response.status_code == 400

    db_session.expire_all()
    assert db_session.get(Usuario, admin_user.usuario_id) is not None


def test_auth_and_admin_responses_never_expose_password_fields(
    client: TestClient,
    member_user: Usuario,
    admin_headers: dict[str, str],
) -> None:
    """Auth and admin JSON payloads must never leak contrasena or password keys."""
    register_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "sec-check-reg@coopfinance.do",
            "password": "SecurePassword123!",
            "nombre": "Security Reg",
            "edad": 28,
            "direccion": "Av. Lincoln #1",
            "telefono": "809-555-9001",
        },
    )
    assert register_resp.status_code == 201
    _assert_no_secret_keys(register_resp.json())

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert login_resp.status_code == 200
    _assert_no_secret_keys(login_resp.json())

    me_resp = client.get("/api/v1/auth/me", headers=admin_headers)
    assert me_resp.status_code == 200
    _assert_no_secret_keys(me_resp.json())

    list_resp = client.get("/api/v1/admin/users", headers=admin_headers)
    assert list_resp.status_code == 200
    _assert_no_secret_keys(list_resp.json())

    create_resp = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "email": "sec-check-admin@coopfinance.do",
            "password": "SecurePassword123!",
            "nombre": "Security Admin Created",
            "edad": 32,
            "direccion": "Av. Winston #2",
            "telefono": "809-555-9002",
            "id_rol": 0,
        },
    )
    assert create_resp.status_code == 201
    _assert_no_secret_keys(create_resp.json())

    update_resp = client.put(
        f"/api/v1/admin/users/{member_user.usuario_id}",
        headers=admin_headers,
        json={
            "email": member_user.email,
            "nombre": "Socio Safe",
            "edad": 29,
            "direccion": "Calle Duarte #42",
            "telefono": "809-555-0002",
            "id_rol": 0,
        },
    )
    assert update_resp.status_code == 200
    _assert_no_secret_keys(update_resp.json())
