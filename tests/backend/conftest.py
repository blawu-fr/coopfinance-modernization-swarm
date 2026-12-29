"""Shared pytest fixtures for isolated FastAPI backend contract tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import main as main_module
from backend.app.auth import create_access_token, hash_password
from backend.app.config import settings
from backend.app.database import Base, get_db
from backend.app.models import Ahorro, Aportacion, Usuario

ADMIN_EMAIL = "admin@coopfinance.do"
ADMIN_PASSWORD = "AdminPass123!"

MEMBER_EMAIL = "socio@coopfinance.do"
MEMBER_PASSWORD = "SocioPass123!"

MEMBER_SAMPLE_SAVINGS: tuple[tuple[Decimal, date], ...] = (
    (Decimal("1000.00"), date(2025, 1, 10)),
    (Decimal("500.50"), date(2025, 2, 10)),
)
MEMBER_SAMPLE_CONTRIBUTIONS: tuple[tuple[Decimal, date], ...] = (
    (Decimal("400.00"), date(2025, 1, 15)),
    (Decimal("350.25"), date(2025, 2, 15)),
)


@pytest.fixture()
def db_engine() -> Generator[Engine, None, None]:
    """Create a fresh isolated in-memory SQLite engine with foreign keys enabled."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(
        dbapi_connection: Any,
        _connection_record: Any,
    ) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def session_factory(db_engine: Engine) -> sessionmaker[Session]:
    """Build a session factory bound to the per-test SQLite engine."""
    return sessionmaker(
        bind=db_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


@pytest.fixture()
def db_session(
    session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session bound to the isolated test database."""
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient wired to the isolated test DB without scheduler."""
    monkeypatch.setattr(settings, "ENABLE_SCHEDULER", False)
    monkeypatch.setattr(settings, "SEED_DEMO_DATA", False)
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(main_module, "init_db", lambda: None)

    app = main_module.create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def admin_user(db_session: Session) -> Usuario:
    """Seed and return an administrator user (id_rol=1)."""
    user = Usuario(
        email=ADMIN_EMAIL,
        contrasena=hash_password(ADMIN_PASSWORD),
        id_rol=1,
        nombre="Admin CoopFinance",
        edad=35,
        direccion="Av. Principal #100",
        telefono="809-555-0001",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def member_user(db_session: Session) -> Usuario:
    """Seed a member (id_rol=0) with sample savings and contribution records."""
    user = Usuario(
        email=MEMBER_EMAIL,
        contrasena=hash_password(MEMBER_PASSWORD),
        id_rol=0,
        nombre="Socio CoopFinance",
        edad=29,
        direccion="Calle Duarte #42",
        telefono="809-555-0002",
    )
    db_session.add(user)
    db_session.flush()

    for monto, fecha in MEMBER_SAMPLE_SAVINGS:
        db_session.add(
            Ahorro(usuario_id=user.usuario_id, monto=monto, fecha_ahorro=fecha)
        )
    for monto, fecha in MEMBER_SAMPLE_CONTRIBUTIONS:
        db_session.add(
            Aportacion(
                usuario_id=user.usuario_id,
                monto=monto,
                fecha_aportacion=fecha,
            )
        )

    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def admin_headers(admin_user: Usuario) -> dict[str, str]:
    """Return Bearer Authorization headers for the seeded admin user."""
    token = create_access_token(
        subject=admin_user.usuario_id,
        id_rol=admin_user.id_rol,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def member_headers(member_user: Usuario) -> dict[str, str]:
    """Return Bearer Authorization headers for the seeded member user."""
    token = create_access_token(
        subject=member_user.usuario_id,
        id_rol=member_user.id_rol,
    )
    return {"Authorization": f"Bearer {token}"}
