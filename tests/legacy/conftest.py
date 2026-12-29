"""Shared pytest fixtures and in-memory SQLite stubs for legacy Flask tests."""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
import types
from collections.abc import Generator, Sequence
from pathlib import Path
from typing import Any

import pytest
from werkzeug.security import generate_password_hash

REPO_ROOT = Path(__file__).resolve().parents[2]
LEGACY_DIR = (
    REPO_ROOT / "legacy_flask" if (REPO_ROOT / "legacy_flask").is_dir() else REPO_ROOT
)

ADMIN_USER_ID = 1
ADMIN_EMAIL = "admin@coopfinance.do"
ADMIN_PASSWORD = "AdminPass123!"
ADMIN_HASH = generate_password_hash(ADMIN_PASSWORD)

SOCIO_USER_ID = 2
SOCIO_EMAIL = "socio@coopfinance.do"
SOCIO_PASSWORD = "SocioPass123!"
SOCIO_HASH = generate_password_hash(SOCIO_PASSWORD)

SEEDED_AHORRO_MONTO = 2500.50
SEEDED_APORTACION_MONTO = 1250.25
SEEDED_PRESTAMO_ID = 1
SEEDED_PRESTAMO_MONTO = 10000.0
SEEDED_PRESTAMO_TASA = 12.0
SEEDED_PRESTAMO_PLAZO = 12
SEEDED_PRESTAMO_FECHA = "2025-01-01"
SEEDED_PRESTAMO_PRIMER_PAGO = "2025-02-01"
SEEDED_PRESTAMO_TIPO_CUENTA = "Ahorros"


class _TestConfig:
    SECRET_KEY = "test-secret"
    TESTING = True
    WTF_CSRF_ENABLED = False
    MAIL_USERNAME = "test@coopfinance.example.com"


class _SQLiteCursorAdapter:
    """Adapter translating MySQL-style ``%s`` placeholders for ``sqlite3``."""

    def __init__(self, cursor: sqlite3.Cursor) -> None:
        self._cursor = cursor

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> None:
        translated = sql.replace("%s", "?")
        if params is None:
            self._cursor.execute(translated)
        else:
            self._cursor.execute(translated, params)

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._cursor.fetchone()

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._cursor.fetchall()

    @property
    def lastrowid(self) -> int | None:
        return self._cursor.lastrowid

    def close(self) -> None:
        self._cursor.close()


class _SQLiteConnectionAdapter:
    """Thin wrapper exposing a MySQLdb-compatible connection surface."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def cursor(self) -> _SQLiteCursorAdapter:
        return _SQLiteCursorAdapter(self._conn.cursor())

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


class _FakeMySQL:
    """Drop-in replacement for ``flask_mysqldb.MySQL`` backed by SQLite."""

    def __init__(self, app: Any = None) -> None:
        self.app = app
        self._conn: _SQLiteConnectionAdapter = _SQLiteConnectionAdapter(
            sqlite3.connect(":memory:")
        )

    @property
    def connection(self) -> _SQLiteConnectionAdapter:
        return self._conn

    def swap_connection(self, conn: sqlite3.Connection) -> None:
        """Replace the underlying SQLite connection with a fresh test DB."""
        old_conn = self._conn
        self._conn = _SQLiteConnectionAdapter(conn)
        old_conn.close()


def _create_and_seed_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE usuarios (
            usuario_id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            contrasena TEXT NOT NULL,
            id_rol INTEGER NOT NULL DEFAULT 0,
            nombre TEXT NOT NULL,
            edad INTEGER NOT NULL,
            direccion TEXT NOT NULL,
            telefono TEXT NOT NULL
        );

        CREATE TABLE ahorros (
            ahorro_id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            monto REAL NOT NULL,
            fecha_ahorro TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE aportaciones (
            aportacion_id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            monto REAL NOT NULL,
            fecha_aportacion TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE prestamos (
            prestamo_id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            monto REAL NOT NULL,
            tasa_interes REAL NOT NULL,
            plazo INTEGER NOT NULL,
            fecha_prestamo TEXT NOT NULL,
            fecha_pago_prestamo TEXT NOT NULL,
            tipo_cuenta TEXT NOT NULL
        );

        CREATE TABLE prestamos_cuotas (
            cuota_id INTEGER PRIMARY KEY AUTOINCREMENT,
            prestamo_id INTEGER NOT NULL,
            numero_cuota INTEGER NOT NULL,
            fecha_pago TEXT NOT NULL,
            monto_cuota REAL NOT NULL
        );
        """
    )

    cur.executemany(
        """
        INSERT INTO usuarios (
            usuario_id, email, contrasena, id_rol, nombre, edad, direccion, telefono
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                ADMIN_USER_ID,
                ADMIN_EMAIL,
                ADMIN_HASH,
                1,
                "Admin Test",
                35,
                "Av. Central 1",
                "809-000-0001",
            ),
            (
                SOCIO_USER_ID,
                SOCIO_EMAIL,
                SOCIO_HASH,
                0,
                "Socio Test",
                28,
                "Calle Luna 42",
                "809-000-0002",
            ),
        ],
    )

    cur.execute(
        """
        INSERT INTO ahorros (ahorro_id, usuario_id, monto, fecha_ahorro)
        VALUES (?, ?, ?, ?)
        """,
        (1, SOCIO_USER_ID, SEEDED_AHORRO_MONTO, "2025-01-10"),
    )

    cur.execute(
        """
        INSERT INTO aportaciones (
            aportacion_id, usuario_id, monto, fecha_aportacion
        ) VALUES (?, ?, ?, ?)
        """,
        (1, SOCIO_USER_ID, SEEDED_APORTACION_MONTO, "2025-01-15"),
    )

    cur.execute(
        """
        INSERT INTO prestamos (
            prestamo_id, usuario_id, monto, tasa_interes, plazo,
            fecha_prestamo, fecha_pago_prestamo, tipo_cuenta
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            SEEDED_PRESTAMO_ID,
            SOCIO_USER_ID,
            SEEDED_PRESTAMO_MONTO,
            SEEDED_PRESTAMO_TASA,
            SEEDED_PRESTAMO_PLAZO,
            SEEDED_PRESTAMO_FECHA,
            SEEDED_PRESTAMO_PRIMER_PAGO,
            SEEDED_PRESTAMO_TIPO_CUENTA,
        ),
    )

    cur.executemany(
        """
        INSERT INTO prestamos_cuotas (
            prestamo_id, numero_cuota, fecha_pago, monto_cuota
        ) VALUES (?, ?, ?, ?)
        """,
        [
            (SEEDED_PRESTAMO_ID, month, f"2025-{month + 1:02d}-01", 888.49)
            if month < 12
            else (SEEDED_PRESTAMO_ID, month, "2026-01-01", 888.49)
            for month in range(1, SEEDED_PRESTAMO_PLAZO + 1)
        ],
    )

    conn.commit()
    return conn


def _install_legacy_stubs() -> None:
    legacy_path = str(LEGACY_DIR)
    if legacy_path in sys.path:
        sys.path.remove(legacy_path)
    sys.path.insert(0, legacy_path)

    if "config" not in sys.modules:
        config_mod = types.ModuleType("config")
        config_mod.config = {"development": _TestConfig}
        sys.modules["config"] = config_mod

    if "flask_mysqldb" not in sys.modules:
        mysqldb_mod = types.ModuleType("flask_mysqldb")
        mysqldb_mod.MySQL = _FakeMySQL
        sys.modules["flask_mysqldb"] = mysqldb_mod


_install_legacy_stubs()

_LEGACY_MODULE_NAME = "_legacy_coopfinance_app"
_LEGACY_APP_MODULE: types.ModuleType | None = None


def _get_legacy_app_module() -> types.ModuleType:
    global _LEGACY_APP_MODULE
    if _LEGACY_APP_MODULE is None:
        spec = importlib.util.spec_from_file_location(
            _LEGACY_MODULE_NAME, LEGACY_DIR / "app.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[_LEGACY_MODULE_NAME] = module
        spec.loader.exec_module(module)
        # Templates render {{ csrf_token() }}, while WTF_CSRF_ENABLED=False keeps
        # form POST tests free of token coupling.
        module.csrf.init_app(module.app)
        module.app.register_error_handler(401, module.status_401)
        module.app.register_error_handler(404, module.status_404)
        _LEGACY_APP_MODULE = module
    return _LEGACY_APP_MODULE


@pytest.fixture()
def legacy_db() -> Generator[_FakeMySQL, None, None]:
    """Provide the legacy DB wrapper bound to a freshly seeded SQLite DB."""
    module = _get_legacy_app_module()
    conn = _create_and_seed_db()
    module.db.swap_connection(conn)
    try:
        yield module.db
    finally:
        conn.close()


@pytest.fixture()
def legacy_app(legacy_db: _FakeMySQL) -> Any:
    """Return the unmodified legacy Flask app wired to the fresh test DB."""
    module = _get_legacy_app_module()
    return module.app


@pytest.fixture()
def client(legacy_app: Any) -> Any:
    """Return a Flask test client for the legacy app."""
    return legacy_app.test_client()


def login_as(client: Any, email: str, password: str) -> Any:
    """Authenticate a Flask test client via the legacy POST /login route."""
    return client.post(
        "/login",
        data={"username": email, "password": password},
        follow_redirects=False,
    )
