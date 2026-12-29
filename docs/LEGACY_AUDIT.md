# CoopFinance Legacy Codebase Audit

> **Scope:** Full static archaeological audit of the baseline Flask + raw MySQL repository (`app.py`, `config_template.py`, `Descripción del Proyecto.txt`, `models/**`, `templates/**`, and `static/css/**`).
> **Baseline Commit:** `74812f5` (`Merge pull request #1 from blawu-fr/01-legacy-baseline`).
> **Status:** Complete. Zero legacy source files modified.

---

## 1. Executive Summary

CoopFinance is a personal cooperative finance web application built with **Flask**, **Flask-MySQLdb** (raw SQL via `MySQLdb` cursors), **Flask-Login**, **Flask-WTF**, **Flask-Mail**, **Werkzeug**, **APScheduler**, and **Jinja2 + Bootstrap 5.3.3**. The repository contains no `requirements.txt`, no database DDL/migration scripts, no automated tests, and no `config.py` (only `config_template.py` with the exported `config` dictionary commented out).

Static inspection uncovered **7 primary verified defects** — 3 security vulnerabilities (`SEC-01`–`SEC-03`), 3 functional/operational bugs (`BUG-01`–`BUG-03`), and 1 severe WCAG accessibility failure (`UX-01`) — alongside a catalog of secondary architectural, reliability, and UX issues.

| ID | Category | Severity | Summary | Primary Location(s) |
| --- | --- | --- | --- | --- |
| `SEC-01` | Security | Critical | String-formatted SQL injection (`.format()`) across 11 DAO queries | `models/ModelUser.py`, `ModelAhorro.py`, `ModelAportacion.py`, `ModelPrestamo.py` |
| `SEC-02` | Security | Critical | Destructive `GET /admin/delete/<int:id>` + `csrf.init_app(app)` and error handlers trapped inside `if __name__ == "__main__":` | `app.py:223-232`, `app.py:370-374`, `templates/admin.html:48-50` |
| `SEC-03` | Security / Integrity | High | `User.password` overloaded with boolean mutation in `ModelUser.login` + `id_rol` omitted in `ModelUser.get_all_users` | `models/ModelUser.py:15,56-61`, `app.py:75` |
| `BUG-01` | Correctness | Critical | Broken loan installment math (cancels `plazo`, omits principal) + `timedelta(days=31)` date drift | `models/ModelPrestamo.py:62,70` |
| `BUG-02` | Operational | High | Background email scheduler placed after blocking `app.run()` (unreachable code) | `app.py:377-380`, `models/ModelSendEmail.py:34-38` |
| `BUG-03` | Data Integrity / Startup | High | Non-atomic multi-table writes in `ModelPrestamo.insert_prestamo` + unconditional crash on missing `config.py` | `models/ModelPrestamo.py:42-52,72`, `app.py:9,28`, `config_template.py:22-24` |
| `UX-01` | Accessibility | High | WCAG AA/AAA contrast failure (`1.30:1`): `#ffffff` / `white` text on `#f0e70d` bright yellow | `static/css/finanzas.css:109-112`, `static/css/admin.css:85-88` |

---

## 2. Complete Module & Route Inventory

### 2.1 Repository File Map

| Path | Lines | Purpose |
| --- | --- | --- |
| `app.py` | 380 | Flask entrypoint, extension wiring, auth decorator, 15 route handlers, error handlers, unreachable scheduler call |
| `config_template.py` | 24 | Config template (`Config`, `DevelopmentConfig`); `config = {'development': DevelopmentConfig}` is commented out |
| `Descripción del Proyecto.txt` | 66 | Functional specification in Spanish (auth, finances, admin CRUD, APScheduler reminders, MVC claims) |
| `README.md` | 3 | Modernization swarm repository overview |
| `models/__init__.py` | 0 | Empty package marker |
| `models/ModelUser.py` | 106 | User DAO (`usuarios` table) |
| `models/ModelAhorro.py` | 43 | Savings DAO (`ahorros` / `Ahorros` table) |
| `models/ModelAportacion.py` | 40 | Contributions DAO (`aportaciones` / `Aportaciones` table) |
| `models/ModelPrestamo.py` | 97 | Loans & installments DAO (`prestamos` / `Prestamos`, `prestamos_cuotas`) |
| `models/ModelSendEmail.py` | 39 | Due-tomorrow email sender & APScheduler bootstrap |
| `models/entities/User.py` | 19 | `User(UserMixin)` entity + `check_password` helper |
| `models/entities/Ahorro.py` | 7 | `Ahorro` entity |
| `models/entities/Aportacion.py` | 7 | `Aportacion` entity |
| `models/entities/Prestamo.py` | 11 | `Prestamo` entity |
| `templates/` | 9 files | Jinja2 templates (`base.html` + 8 views) |
| `static/css/` | 8 files | Per-page CSS (`main.css` is orphaned / unreferenced) |
| `static/img/` | 3 files | `logo.jpg`, `logo_2.jpg` (used in auth views), `flask.png` (unused) |

### 2.2 Flask Routes (`app.py`)

`app.py` declares **15 `@app.route` handlers**: 14 functional application routes plus 1 unauthenticated debug route (`/test-email`).

| # | Route | HTTP Methods | Function | Lines | Auth / Decorators | Template / Action |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `/` | `GET` | `index()` | `65–67` | Public | Redirects to `url_for('login')` |
| 2 | `/login` | `GET`, `POST` | `login()` | `69–92` | Public | Renders `auth/login.html`; redirects admin (`id_rol == 1`) to `admin`, members to `finanzas` |
| 3 | `/register` | `GET`, `POST` | `register()` | `94–143` | Public | Renders `auth/register.html`; creates user via `ModelUser.create_user`, redirects to `login` |
| 4 | `/admin` | `GET` | `admin()` | `147–154` | `@admin_required`, `@login_required` | Loads all users + N+1 loans; renders `admin.html` |
| 5 | `/admin/create` | `POST` | `create_user()` | `156–204` | `@admin_required`, `@login_required` | Creates user (duplicated from `register()`); redirects to `admin` |
| 6 | `/admin/edit/<int:id>` | `POST` | `edit_user(id)` | `207–221` | `@admin_required`, `@login_required` | Updates user via `ModelUser.update_user`; redirects to `admin` |
| 7 | `/admin/delete/<int:id>` | `GET` | `delete_user(id)` | `223–232` | `@admin_required`, `@login_required` | **Destructive GET** — deletes user immediately; redirects to `admin` |
| 8 | `/admin/add_prestamo` | `POST` | `add_prestamo()` | `234–292` | `@admin_required`, `@login_required` | Inserts loan, installments, and deposit via `ModelPrestamo.insert_prestamo`; redirects to `admin` |
| 9 | `/aportaciones` | `GET` | `aportaciones()` | `295–299` | `@login_required` | Renders `aportaciones.html` for `current_user.id` |
| 10 | `/ahorros` | `GET` | `ahorros()` | `301–305` | `@login_required` | Renders `ahorros.html` for `current_user.id` |
| 11 | `/prestamos` | `GET` | `prestamos()` | `307–311` | `@login_required` | Renders `prestamos.html` for `current_user.id` |
| 12 | `/finanzas` | `GET` | `finanzas()` | `313–331` | `@login_required` | Loads savings, contributions, loans, totals, per-loan installments & next due date (2N+1 queries); renders `finanzas.html` |
| 13 | `/home` | `GET` | `home()` | `333–336` | `@login_required` | Renders minimal `home.html` greeting |
| 14 | `/logout` | `GET` | `logout()` | `339–342` | Public | Calls `logout_user()`; redirects to `login` |
| 15 | `/test-email` | `GET` | `test_email()` | `345–361` | **None (Unauthenticated)** | Debug endpoint sending SMTP email to hardcoded `demo@coopfinance.example.com`; leaks raw exceptions |

Non-route handlers in `app.py`: `load_user(id)` (`47–49`), `admin_required(f)` (`52–62`), `status_401(error)` (`364–365`), `status_404(error)` (`367–368`).

### 2.3 DAO Models (`models/Model*.py`)

| Class / File | Method | Lines | SQL Binding Style | Table Name(s) Used | Notes |
| --- | --- | --- | --- | --- | --- |
| `ModelUser` (`models/ModelUser.py`) | `login(self, db, user)` | `7–20` | **`.format()` (SQLi)** | `usuarios` | Mutates `user.password` to `bool` (`L15`) |
| `ModelUser` (`models/ModelUser.py`) | `get_by_id(self, db, id)` | `25–37` | **`.format()` (SQLi)** | `usuarios` | Omits `edad`, `direccion`, `telefono` |
| `ModelUser` (`models/ModelUser.py`) | `create_user(self, db, user, edad, direccion, telefono)` | `40–50` | **`.format()` (SQLi)** | `usuarios` | Unquoted `{}` for `edad`; omits `id_rol` |
| `ModelUser` (`models/ModelUser.py`) | `get_all_users(cls, db)` | `53–68` | Static (no params) | `usuarios` | Omits `id_rol`; passes `None` (`L61`) |
| `ModelUser` (`models/ModelUser.py`) | `update_user(cls, db, id, username, nombre, edad, direccion, telefono)` | `71–80` | **`.format()` (SQLi)** | `usuarios` | Unquoted `{}` for `edad`; ignores `rowcount` |
| `ModelUser` (`models/ModelUser.py`) | `delete_user(cls, db, id)` | `83–91` | **`.format()` (SQLi)** | `usuarios` | Ignores `rowcount` |
| `ModelUser` (`models/ModelUser.py`) | `get_user_by_email_and_phone(cls, db, email, telefono)` | `94–106` | Parameterized (`%s`) | `usuarios` | Unused dead code in `app.py` |
| `ModelAhorro` (`models/ModelAhorro.py`) | `get_by_user_id(cls, db, usuario_id)` | `6–18` | **`.format()` (SQLi)** | `Ahorros` | Uppercase table name |
| `ModelAhorro` (`models/ModelAhorro.py`) | `get_total_ahorros_by_user_id(cls, db, user_id)` | `23–31` | **`.format()` (SQLi)** | `ahorros` | Lowercase table name; returns `0.0` if `NULL` |
| `ModelAhorro` (`models/ModelAhorro.py`) | `insert_ahorro(cls, db, usuario_id, monto)` | `35–43` | Parameterized (`%s`) | `Ahorros` | Calls `db.connection.commit()` directly (`L41`) |
| `ModelAportacion` (`models/ModelAportacion.py`) | `get_by_user_id(cls, db, usuario_id)` | `5–17` | **`.format()` (SQLi)** | `Aportaciones` | Uppercase table name |
| `ModelAportacion` (`models/ModelAportacion.py`) | `get_total_aportaciones_by_user_id(cls, db, user_id)` | `20–28` | **`.format()` (SQLi)** | `aportaciones` | Lowercase table name; returns `0.0` if `NULL` |
| `ModelAportacion` (`models/ModelAportacion.py`) | `insert_aportacion(cls, db, usuario_id, monto)` | `31–39` | Parameterized (`%s`) | `Aportaciones` | Calls `db.connection.commit()` directly (`L37`) |
| `ModelPrestamo` (`models/ModelPrestamo.py`) | `get_by_user_id(cls, db, usuario_id)` | `8–20` | **`.format()` (SQLi)** | `Prestamos` | Uppercase table name |
| `ModelPrestamo` (`models/ModelPrestamo.py`) | `get_total_prestamos_by_user_id(cls, db, user_id)` | `24–32` | **`.format()` (SQLi)** | `prestamos` | Lowercase table name; returns `0.0` if `NULL` |
| `ModelPrestamo` (`models/ModelPrestamo.py`) | `insert_prestamo(cls, db, prestamo)` | `36–56` | Parameterized (`%s`) | `prestamos` | Commits prematurely at `L43` before child inserts |
| `ModelPrestamo` (`models/ModelPrestamo.py`) | `insert_prestamo_cuotas(cls, db, prestamo_id, monto, plazo, fecha_inicio_pago, tasa_interes)` | `59–74` | Parameterized (`%s`) | `prestamos_cuotas` | Broken math (`L62`); `timedelta(days=31)` (`L70`); separate commit (`L72`) |
| `ModelPrestamo` (`models/ModelPrestamo.py`) | `get_cuotas_by_prestamo_id(cls, db, prestamo_id)` | `77–86` | Parameterized (`%s`) | `prestamos_cuotas` | Returns list of `dict` instead of entity |
| `ModelPrestamo` (`models/ModelPrestamo.py`) | `get_fecha_siguiente_pago(cls, db, prestamo_id)` | `89–97` | Parameterized (`%s`) | `prestamos_cuotas` | `ORDER BY fecha_pago ASC LIMIT 1` (ignores today/paid status) |
| `ModelSendEmail` (`models/ModelSendEmail.py`) | `send_reminder_emails(cls, app, db, mail)` | `8–28` | Static (MySQL `DATE_ADD`) | `prestamos_cuotas`, `prestamos`, `usuarios` | Swallows errors via `print(f"Error: {e}")` (`L28`) |
| `ModelSendEmail` (`models/ModelSendEmail.py`) | `schedule_reminder_emails(cls, app, db, mail)` | `34–38` | N/A | N/A | Unreachable in `app.py:380`; `interval` of `days=1` |

### 2.4 Entities (`models/entities/*.py`)

| Class / File | Lines | Constructor Signature & Attributes | Methods |
| --- | --- | --- | --- |
| `User(UserMixin)` (`models/entities/User.py`) | 19 | `(id, username, password, id_rol, nombre="")` — dynamic attrs `edad`, `direccion`, `telefono` attached in `get_all_users`, and `prestamos` attached in `app.py:153` | `@classmethod check_password(self, hashed_password, password)` (wraps `werkzeug.security.check_password_hash`) |
| `Ahorro` (`models/entities/Ahorro.py`) | 7 | `(id, usuario_id, monto, fecha_ahorro)` | None |
| `Aportacion` (`models/entities/Aportacion.py`) | 7 | `(id, usuario_id, monto, fecha_aportacion)` | None |
| `Prestamo` (`models/entities/Prestamo.py`) | 11 | `(id, usuario_id, monto, tasa_interes, plazo, fecha_prestamo, fecha_pago_prestamo, tipo_cuenta)` | None |

### 2.5 Jinja2 Templates (`templates/`)

| Template | Lines | Extends | Custom CSS | Key Observations |
| --- | --- | --- | --- | --- |
| `templates/base.html` | 28 | — | Bootstrap 5.3.3 CDN | `<html lang="en">` despite Spanish copy; no Font Awesome import; all flashes styled `alert-primary`; `text-center` on `<body>` |
| `templates/auth/login.html` | 29 | `base.html` | `login.css` | Mixed English/Spanish ("Please sign in" vs "Correo"); `type="text"` for email; empty `alt=""` on logo |
| `templates/auth/register.html` | 42 | `base.html` | `register.css` | Mixed English/Spanish; no `type="email"`/`tel` or `required`; no link back to login |
| `templates/admin.html` | 180 | `base.html` | `admin.css` | Orphaned CSRF input (`L7`); `<form method="get">` delete button (`L48–50`); uses unloaded `fas` icon classes; text inputs for numeric/enum loan fields |
| `templates/finanzas.html` | 163 | `base.html` | `finanzas.css` | Orphaned CSRF input (`L33`); tabs lack ARIA roles/keyboard nav; `fecha_siguiente_pago` passed by `app.py:331` is never rendered |
| `templates/ahorros.html` | 31 | `base.html` | `ahorros.css` | Orphaned CSRF input (`L9`); no nav/back/logout links |
| `templates/aportaciones.html` | 31 | `base.html` | `aportaciones.css` | Orphaned CSRF input (`L10`); no nav/back/logout links |
| `templates/prestamos.html` | 39 | `base.html` | `prestamos.css` | Orphaned CSRF input (`L10`); no nav/back/logout links |
| `templates/home.html` | 9 | `base.html` | None | Orphaned CSRF input (`L7`); dead-end welcome page with only a Logout button |

---

## 3. Reconstructed Database Schema (ERD)

No SQL DDL file exists in the repository. The following entity-relationship diagram is reconstructed verbatim from the raw SQL `SELECT`, `INSERT`, `UPDATE`, `DELETE`, and `JOIN` statements across `models/Model*.py`.

```mermaid
erDiagram
    usuarios ||--o{ ahorros : "usuario_id"
    usuarios ||--o{ aportaciones : "usuario_id"
    usuarios ||--o{ prestamos : "usuario_id"
    prestamos ||--o{ prestamos_cuotas : "prestamo_id"

    usuarios {
        int usuario_id PK
        varchar email
        varchar contrasena
        int id_rol "DB default inferred (not in INSERT)"
        varchar nombre
        int edad
        varchar direccion
        varchar telefono
    }

    ahorros {
        int ahorro_id PK
        int usuario_id FK
        decimal monto
        datetime fecha_ahorro "DB default inferred (not in INSERT)"
    }

    aportaciones {
        int aportacion_id PK
        int usuario_id FK
        decimal monto
        datetime fecha_aportacion "DB default inferred (not in INSERT)"
    }

    prestamos {
        int prestamo_id PK
        int usuario_id FK
        decimal monto
        decimal tasa_interes
        int plazo
        date fecha_prestamo
        date fecha_pago_prestamo
        varchar tipo_cuenta "Ahorros or Aportaciones"
    }

    prestamos_cuotas {
        int cuota_id PK "Inferred surrogate key"
        int prestamo_id FK
        int numero_cuota
        date fecha_pago
        decimal monto_cuota
    }
```

> **Note:** `usuarios.email` has no explicit uniqueness check in `app.py` or `ModelUser.py`; `ModelPrestamo.insert_prestamo` omits `ahorro_id`/`aportacion_id`/`fecha_ahorro`/`fecha_aportacion` (relying on database `AUTO_INCREMENT` and `CURRENT_TIMESTAMP` defaults). Foreign key `ON DELETE CASCADE` behavior is unverified because DDL is absent — if absent in MySQL, `DELETE FROM usuarios` fails for users with child rows.

---

## 4. Verified Primary Defect Catalog

### `SEC-01` — String-Formatted SQL Injection (`.format()`) Across 4 DAOs

- **Severity:** Critical (CWE-89)
- **Affected Files & Lines:**
  - `models/ModelUser.py:10-12` (`login`) — `email` interpolated into `'{}'`
  - `models/ModelUser.py:28-30` (`get_by_id`) — `id` interpolated into `'{}'`
  - `models/ModelUser.py:43-46` (`create_user`) — `username`, `password`, `nombre`, `direccion`, `telefono` inside `'{}'`, and **`edad` unquoted `{}`** (numeric SQLi without quotes)
  - `models/ModelUser.py:74-76` (`update_user`) — `username`, `nombre`, `direccion`, `telefono`, `id` inside `'{}'`, and **`edad` unquoted `{}`**
  - `models/ModelUser.py:86-87` (`delete_user`) — `id` interpolated into `'{}'`
  - `models/ModelAhorro.py:9-10` (`get_by_user_id`) — `usuario_id` interpolated into `'{}'`
  - `models/ModelAhorro.py:26-27` (`get_total_ahorros_by_user_id`) — `user_id` interpolated into `'{}'`
  - `models/ModelAportacion.py:8-9` (`get_by_user_id`) — `usuario_id` interpolated into `'{}'`
  - `models/ModelAportacion.py:23-24` (`get_total_aportaciones_by_user_id`) — `user_id` interpolated into `'{}'`
  - `models/ModelPrestamo.py:11-12` (`get_by_user_id`) — `usuario_id` interpolated into `'{}'`
  - `models/ModelPrestamo.py:27-28` (`get_total_prestamos_by_user_id`) — `user_id` interpolated into `'{}'`
- **Contrast — Methods That Properly Used Parameterized `%s`:**
  - `models/ModelUser.py:97-99` (`get_user_by_email_and_phone`, unused)
  - `models/ModelAhorro.py:38-40` (`insert_ahorro`)
  - `models/ModelAportacion.py:34-36` (`insert_aportacion`)
  - `models/ModelPrestamo.py:39-42` (`insert_prestamo`)
  - `models/ModelPrestamo.py:66-69` (`insert_prestamo_cuotas`)
  - `models/ModelPrestamo.py:80-81` (`get_cuotas_by_prestamo_id`)
  - `models/ModelPrestamo.py:92-93` (`get_fecha_siguiente_pago`)
- **Code Excerpt (`models/ModelUser.py:10-12` and `43-46`):**
  ```python
  sql="""select usuario_id,email,contrasena,id_rol,nombre from usuarios 
          where email = '{}'""".format(user.username)
  cursor.execute(sql)
  ```
  ```python
  sql = """INSERT INTO usuarios (email, contrasena, nombre, edad, direccion, telefono) 
           VALUES ('{}', '{}', '{}', {}, '{}', '{}')""".format(
              user.username, user.password, user.nombre, edad, direccion, telefono)
  cursor.execute(sql)
  ```
- **Impact:** Pre-authentication SQL injection on `/login` (`username`) and `/register` (`username`, `nombre`, `edad`, `direccion`, `telefono`) enables arbitrary database reads, authentication bypass (e.g., `UNION SELECT` supplying a known password hash and `id_rol = 1`), and destructive writes. The inconsistent mix of `.format()` and `%s` proves parameterization was known to the author but not enforced.

---

### `SEC-02` — Destructive `GET /admin/delete/<int:id>` + Inactive CSRF & Error Handlers

- **Severity:** Critical (CWE-352, CWE-749)
- **Affected Files & Lines:**
  - `app.py:223-232` (`delete_user`) — `@app.route('/admin/delete/<int:id>')` omits `methods=['POST']`/`['DELETE']`, defaulting to `GET`
  - `templates/admin.html:48-50` — submits deletion via `<form action="{{ url_for('delete_user', id=user.id) }}" method="get" class="delete-form">` with no CSRF token and no confirmation prompt
  - `app.py:31` & `app.py:370-374` — `csrf = CSRFProtect()` is instantiated globally, but `csrf.init_app(app)` and both `app.register_error_handler(...)` calls are trapped inside `if __name__ == "__main__":`
- **Code Excerpt (`app.py:223-227` and `370-374`):**
  ```python
  @app.route('/admin/delete/<int:id>')
  @admin_required
  @login_required
  def delete_user(id):
      success = ModelUser.delete_user(db, id)
  ```
  ```python
  if __name__ == "__main__":
      csrf.init_app(app)

      app.register_error_handler(401, status_401)
      app.register_error_handler(404, status_404)
  ```
- **Impact:**
  1. Any authenticated admin visiting a malicious webpage containing `<img src="https://coop/admin/delete/2">`, link prefetcher, or browser crawler silently deletes users via cross-site `GET` (Flask-WTF exempts `GET` from CSRF checks even when enabled).
  2. When deployed under a WSGI server (as recommended in `Descripción del Proyecto.txt:66`, e.g., Gunicorn) or `flask run`, `__name__ != "__main__"`, so `csrf.init_app(app)` **never runs** — leaving every `POST` route unprotected against CSRF and causing custom `401`/`404` handlers to never register.

---

### `SEC-03` — Overloaded `User.password` Boolean Mutation & Missing `id_rol` in `get_all_users`

- **Severity:** High (CWE-840 / Type Confusion & Incomplete Entity Hydration)
- **Affected Files & Lines:**
  - `models/ModelUser.py:14-16` (`login`) — replaces the password string on `User.password` with the `bool` result of `User.check_password(row[2], user.password)`
  - `app.py:74-76` (`login`) — evaluates `if logged_user.password:` as an authentication boolean
  - `models/ModelUser.py:56-61` (`get_all_users`) — `SELECT` omits `id_rol`, passing `None` into `User(row[0], row[1], None, None, row[2])`
- **Code Excerpt (`models/ModelUser.py:15` and `56-61`):**
  ```python
  user=User(row[0],row[1],User.check_password(row[2],user.password),row[3],row[4])
  ```
  ```python
  sql = """SELECT usuario_id, email, nombre, edad, direccion, telefono FROM usuarios"""
  ...
  user = User(row[0], row[1], None, None, row[2])
  ```
- **Impact:**
  1. Any future refactor or middleware that assumes `user.password` is a hash or non-empty string breaks authentication; passing a truthy non-empty hash string into `User.password` would silently bypass password checking in `app.py:75` (`if logged_user.password:`).
  2. Administrators cannot see user roles in `/admin`, cannot distinguish fellow admins (`id_rol == 1`) from members (`id_rol != 1`), and risk accidentally deleting admin accounts via `delete_user`.

---

### `BUG-01` — Broken Installment Math & `timedelta(days=31)` Date Drift

- **Severity:** Critical (Financial Calculation Defect)
- **Affected Files & Lines:**
  - `models/ModelPrestamo.py:62` — installment amount formula
  - `models/ModelPrestamo.py:70` — fixed 31-day increment
- **Code Excerpt (`models/ModelPrestamo.py:62-70`):**
  ```python
  monto_cuota = (monto * tasa_interes * plazo) / plazo
  fecha_pago = datetime.strptime(fecha_inicio_pago, "%Y-%m-%d")

  for cuota in range(1, plazo + 1):
      sql = """INSERT INTO prestamos_cuotas (prestamo_id, numero_cuota, fecha_pago, monto_cuota) 
               VALUES (%s, %s, %s, %s)"""
      values = (prestamo_id, cuota, fecha_pago.strftime("%Y-%m-%d"), monto_cuota) #agregar interes
      cursor.execute(sql, values)
      fecha_pago += timedelta(days=31)  # Incrementar la fecha de pago en un mes
  ```
- **Impact:**
  1. **Algebraic cancellation & omitted principal:** `(monto * tasa_interes * plazo) / plazo` simplifies identically to `monto * tasa_interes`. It completely **cancels out `plazo`**, **omits principal repayment**, and **does not divide APR by 12 or 100**. Example for a \$12,000 loan at `tasa_interes = 12` (12% APR) over `plazo = 12` months:
     - Legacy (`tasa_interes = 12`): charges **\$144,000.00/month** (\$1,728,000.00 total!).
     - Legacy (`tasa_interes = 0.12`): charges **\$1,440.00/month** (\$17,280.00 total, 44% interest).
     - Correct French amortization: **\$1,066.19/month** (\$12,794.28 total, \$794.28 interest).
     - If `plazo == 0`, Python raises `ZeroDivisionError`.
     - If `tasa_interes == 0`, legacy charges **\$0.00/month** (total loan forgiveness).
  2. **Calendar drift:** Adding `timedelta(days=31)` shifts due dates forward across 28/29/30-day months. A 12-month loan starting `2025-01-31` **skips February completely** (installment #2 jumps to `2025-03-03`) and installment #12 lands on `2026-01-07` (`11 × 31 = 341` days vs `334` calendar days to `2025-12-31`, a **+7-day drift** within a single year).

---

### `BUG-02` — Unreachable Background Email Scheduler

- **Severity:** High (Dead Operational Feature)
- **Affected Files & Lines:**
  - `app.py:377-380` — `ModelSendEmail.schedule_reminder_emails` placed **after** blocking `app.run()`
  - `models/ModelSendEmail.py:34-38` — APScheduler configuration
- **Code Excerpt (`app.py:377-380`):**
  ```python
  app.run()

  # Schedule los recordatorios por correo   
  ModelSendEmail.schedule_reminder_emails(app, db, mail)
  ```
- **Impact:** `app.run()` blocks the main thread for the entire lifetime of the Flask server. Line 380 executes **only after the server is shutting down**, at which point the scheduler starts and immediately exits via `atexit` (`ModelSendEmail.py:38`). No automated loan payment reminder emails are ever sent. Furthermore, even if moved before `app.run()`, Flask's `DEBUG=True` reloader (`config_template.py:5`) would spawn duplicate schedulers, and `trigger="interval", days=1` (`ModelSendEmail.py:36`) has no fixed daily run time or idempotency guard.

---

### `BUG-03` — Non-Atomic Multi-Table Writes & Import-Time Crash Without `config.py`

- **Severity:** High (Data Corruption & Unbootable App)
- **Affected Files & Lines:**
  - `models/ModelPrestamo.py:42-52` (`insert_prestamo`) — commits `prestamos` row at `L43` before calling `insert_prestamo_cuotas` (`L46`, commits separately at `L72`) and `ModelAhorro.insert_ahorro` (`L50`, commits at `ModelAhorro.py:41`) / `ModelAportacion.insert_aportacion` (`L52`, commits at `ModelAportacion.py:37`)
  - `app.py:9` & `app.py:28` — unconditional `from config import config` and hardcoded `config['development']`
  - `config_template.py:22-24` — exported `config` dictionary is commented out
- **Code Excerpt (`models/ModelPrestamo.py:42-52`):**
  ```python
  cursor.execute(sql, values)
  db.connection.commit()

  prestamo_id = cursor.lastrowid
  cls.insert_prestamo_cuotas(db, prestamo_id, prestamo.monto, prestamo.plazo, prestamo.fecha_pago_prestamo,prestamo.tasa_interes)
  
  # Insertar un nuevo registro de ahorro con el monto del préstamo
  if prestamo.tipo_cuenta == 'Ahorros':
      ModelAhorro.insert_ahorro(db, prestamo.usuario_id, prestamo.monto)
  elif prestamo.tipo_cuenta == 'Aportaciones':
      ModelAportacion.insert_aportacion(db, prestamo.usuario_id, prestamo.monto)
  ```
- **Impact:**
  1. **Partial ledger corruption:** If `fecha_pago_prestamo` is invalid, `plazo == 0`, or the savings/contributions insert fails, the `prestamos` row is **already permanently committed** with zero installments and/or zero account deposit — and no `rollback()` exists anywhere in the codebase.
  2. **Silent skip on `tipo_cuenta`:** If an admin mistypes the free-text `tipo_cuenta` field (`templates/admin.html:154`), e.g., `"ahorros"` (lowercase), neither `if` nor `elif` matches, silently skipping the deposit while returning `True`.
  3. **Startup crash:** Importing `app.py` raises `ModuleNotFoundError: No module named 'config'` if `config.py` is absent (and copying `config_template.py` verbatim raises `ImportError: cannot import name 'config' from 'config'` because lines 22–24 are commented out).

---

### `UX-01` — Severe WCAG Contrast Failure (`#ffffff` on `#f0e70d`)

- **Severity:** High (WCAG 2.1 Level AA & AAA Failure — SC 1.4.3 Contrast Minimum)
- **Affected Files & Lines:**
  - `static/css/finanzas.css:109-112` (`.tab.active`)
  - `static/css/admin.css:85-88` (`.view-loans-btn`, also mis-commented `/* Rojo */`)
- **Code Excerpt (`static/css/finanzas.css:109-112` & `static/css/admin.css:85-88`):**
  ```css
  .tab.active {
      background-color: #f0e70d;
      color: white;
  }
  ```
  ```css
  .view-loans-btn {
      background-color: #f0e70d; /* Rojo */
      border: none;
      color: white;
  ```
- **Exact WCAG 2.1 Relative Luminance Computation:**
  - Foreground `#ffffff` (`255, 255, 255`): $L_{\text{fg}} = 1.0000$
  - Background `#f0e70d` (`240, 231, 13`): normalized sRGB `(0.9412, 0.9059, 0.0510)` → linearized `(0.8714, 0.7991, 0.0040)`
  - $L_{\text{bg}} = 0.2126(0.8714) + 0.7152(0.7991) + 0.0722(0.0040) = 0.7571$
  - Contrast ratio:
    $$CR = \frac{L_{\text{fg}} + 0.05}{L_{\text{bg}} + 0.05} = \frac{1.0500}{0.8071} = \mathbf{1.30:1}$$
- **Additional Contrast Failures Found Across `static/css/`:**

| Selector | File & Lines | Foreground | Background | Ratio | WCAG AA Normal (`4.5:1`) |
| --- | --- | --- | --- | --- | --- |
| `.tab.active` | `static/css/finanzas.css:109-112` | `white` | `#f0e70d` | **1.30:1** | Fail |
| `.view-loans-btn` | `static/css/admin.css:85-88` | `white` | `#f0e70d` | **1.30:1** | Fail |
| `h1` | `static/css/aportaciones.css:8-10` | `#03A9F4` | `#ffffff` | **2.63:1** | Fail |
| `.edit-btn`, `.create-btn` | `static/css/admin.css:59-62, 110-113` | `white` | `#4CAF50` | **2.78:1** | Fail |
| `h1` | `static/css/ahorros.css:8-10` | `#4CAF50` | `#ffffff` | **2.78:1** | Fail |
| `h1` | `static/css/prestamos.css:8-10` | `#FF5722` | `#ffffff` | **3.16:1** | Fail (large text only) |
| `.delete-btn` | `static/css/admin.css:73-76` | `white` | `#f44336` | **3.68:1** | Fail |
| `.logout-btn` | `static/css/admin.css:33-35` | `#fff` | `#e83838` | **4.16:1** | Fail |
| `.text-body-secondary` | `static/css/register.css:69-71` | `#6c757d` | `#f7f7f7` | **4.38:1** | Fail |
| `.admin-header`, `.table th` | `static/css/admin.css:15-16`, `finanzas.css:53-56` | `#fff` / `white` | `#148936` | **4.51:1** | Marginal pass |

- **Impact:** Active dashboard tab labels (`Ahorros`, `Aportaciones`, `Préstamos`, `Cuotas`) and the admin `Ver Préstamos` button are virtually unreadable on both standard and dimmed displays, violating WCAG 2.1 AA (`4.5:1`) by more than **3.4×**.

---

## 5. Secondary Findings

| # | Area | Location(s) | Finding |
| --- | --- | --- | --- |
| 1 | Security | `app.py:345-361` | `/test-email` is unauthenticated, sends SMTP email to hardcoded `demo@coopfinance.example.com`, and returns raw exception text (`L358`, `L361`). |
| 2 | Security | `app.py:86,89` | Login error messages distinguish `"Usuario no encontrado..."` from `"Contraseña inválida..."`, enabling account enumeration. |
| 3 | Security | `app.py:223-232` | No guard prevents an admin from deleting their own account (self-lockout). |
| 4 | Portability | `ModelAhorro.py:9,26,38`, `ModelAportacion.py:8,23,34`, `ModelPrestamo.py:11,27,39`, `ModelSendEmail.py:14` | Inconsistent table casing (`Ahorros`/`ahorros`, `Aportaciones`/`aportaciones`, `Prestamos`/`prestamos`) breaks on case-sensitive Linux MySQL (`lower_case_table_names=0`). |
| 5 | Auth Design | `app.py:148-149, 157-158, 208-209, 224-225, 235-236` | `@admin_required` is stacked *above* `@login_required`, so `admin_required` handles `is_authenticated` first and `@login_required` is redundant. `login_manager_app.login_view` is also never set. |
| 6 | Duplication | `app.py:94-143` vs `app.py:156-204` | `register()` and `create_user()` duplicate identical form extraction, 6 field checks, hashing, and DAO calls. |
| 7 | Data Consistency | `app.py:133,196` vs `models/ModelUser.py:43-45` | `User(0, username, hashed_password, 0, nombre)` hardcodes `id_rol=0`, whereas `ModelUser.create_user` omits `id_rol` from `INSERT` and relies on an undocumented DB default. |
| 8 | Input Validation | `app.py:72,211-215,275-281` | `login()` and `edit_user()` index `request.form[...]` directly (unhandled `400 BadRequest`); `add_prestamo()` allows negative/zero `monto`, negative `tasa_interes`, negative/zero `plazo`, and arbitrary `tipo_cuenta`. |
| 9 | Logic Bug | `models/ModelPrestamo.py:89-97` | `get_fecha_siguiente_pago` runs `ORDER BY fecha_pago ASC LIMIT 1` with no `>= today` or paid-status filter, so it permanently returns installment #1. |
| 10 | Error Handling | `models/ModelUser.py`, `ModelAhorro.py`, `ModelAportacion.py`, `ModelPrestamo.py` | Every DAO wraps failures with `except Exception as ex: raise Exception(ex)`, stripping original exception classes and tracebacks. `ModelSendEmail.py:27-28` swallows failures via `print()`. |
| 11 | Performance | `app.py:151-153`, `app.py:327-329` | N+1 query loops in `/admin` (1 + U queries) and `/finanzas` (6 + 2P queries) with no pagination. |
| 12 | Dead Code & Assets | `ModelUser.py:94-106`, `app.py:329-331`, `static/css/main.css`, `static/img/flask.png` | `get_user_by_email_and_phone`, `fecha_siguiente_pago` template variable, `main.css`, `flask.png`, and imports `abort`/`datetime`/`generate_password_hash` (`app.py:2,8`, `ModelAhorro.py:2`, `User.py:1`) are unused. |
| 13 | Templates / A11y | `templates/base.html:2`, `admin.html:7,9-10,38-45`, `finanzas.html:33,35-40` | `<html lang="en">` on Spanish UI; Font Awesome `fas` icons referenced in `admin.html` without loading Font Awesome; orphaned CSRF inputs outside `<form>` tags; missing ARIA tab semantics and inline edit `<label>`s; misleading CSS comments (`/* Rojo */` on yellow, `/* azul */` on green). |
| 14 | Code Hygiene | `ModelUser.py:7,25,40`, `entities/User.py:15` | `@classmethod` methods use `self` instead of `cls`. |
| 15 | Testability | Repository root | No `requirements.txt`, `pyproject.toml`, SQL schema, migration tooling, linter config, or automated tests. |
