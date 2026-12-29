"""Contract tests for health check and authentication API routes."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth import verify_password
from backend.app.models import Usuario
from tests.backend.conftest import MEMBER_EMAIL, MEMBER_PASSWORD


def test_health_check(client: TestClient) -> None:
    """GET /health returns HTTP 200 with status ok."""
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"


def test_register_creates_member_with_hashed_password(
    client: TestClient,
    db_session: Session,
) -> None:
    """POST /api/v1/auth/register creates role-0 member, hashes password, returns 201."""
    raw_password = "NewMemberPass123!"
    payload = {
        "email": "NewMember@CoopFinance.DO",
        "password": raw_password,
        "nombre": "  María Pérez  ",
        "edad": 27,
        "direccion": "  Calle El Conde #10  ",
        "telefono": "  809-555-1111  ",
    }

    response = client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "newmember@coopfinance.do"
    assert body["id_rol"] == 0
    assert body["nombre"] == "María Pérez"
    assert body["edad"] == 27
    assert body["direccion"] == "Calle El Conde #10"
    assert body["telefono"] == "809-555-1111"
    assert "contrasena" not in body
    assert "password" not in body

    db_session.expire_all()
    stored = db_session.execute(
        select(Usuario).where(Usuario.email == "newmember@coopfinance.do")
    ).scalar_one()
    assert stored.id_rol == 0
    assert stored.contrasena != raw_password
    assert verify_password(raw_password, stored.contrasena)


def test_register_duplicate_email_returns_409(
    client: TestClient,
    member_user: Usuario,
) -> None:
    """POST /api/v1/auth/register with an existing email must return HTTP 409."""
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": member_user.email,
            "password": "AnotherPassword123!",
            "nombre": "Duplicado",
            "edad": 30,
            "direccion": "Calle Falsa #123",
            "telefono": "809-555-2222",
        },
    )
    assert response.status_code == 409


def test_login_valid_credentials_returns_bearer_token(
    client: TestClient,
    member_user: Usuario,
) -> None:
    """POST /api/v1/auth/login returns 200, Bearer JWT, and user without contrasena."""
    response = client.post(
        "/api/v1/auth/login",
        json={"email": MEMBER_EMAIL, "password": MEMBER_PASSWORD},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str)
    assert len(body["access_token"]) > 20
    user = body["user"]
    assert user["usuario_id"] == member_user.usuario_id
    assert user["email"] == member_user.email
    assert user["id_rol"] == 0
    assert "contrasena" not in user
    assert "password" not in user


def test_login_uniform_401_for_unknown_email_and_wrong_password(
    client: TestClient,
    member_user: Usuario,
) -> None:
    """POST /api/v1/auth/login returns identical 401 message for bad email or pass."""
    unknown_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "no-existe@coopfinance.do", "password": MEMBER_PASSWORD},
    )
    wrong_pw_resp = client.post(
        "/api/v1/auth/login",
        json={"email": member_user.email, "password": "WrongPassword999!"},
    )

    assert unknown_resp.status_code == 401
    assert wrong_pw_resp.status_code == 401
    assert unknown_resp.json()["detail"] == "Credenciales inválidas."
    assert wrong_pw_resp.json()["detail"] == "Credenciales inválidas."


def test_me_endpoint_authenticated_and_rejections(
    client: TestClient,
    member_user: Usuario,
    member_headers: dict[str, str],
) -> None:
    """GET /api/v1/auth/me returns profile for valid JWT and 401 otherwise."""
    ok_resp = client.get("/api/v1/auth/me", headers=member_headers)
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["usuario_id"] == member_user.usuario_id
    assert body["email"] == member_user.email
    assert "contrasena" not in body

    missing_resp = client.get("/api/v1/auth/me")
    assert missing_resp.status_code == 401

    malformed_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-valid-jwt-token"},
    )
    assert malformed_resp.status_code == 401
