# CoopFinance Modernization & Migration Plan

> **Purpose:** Target architecture, REST API contract, SQLAlchemy 2.0 schema, financial math specification, accessible design system, and phased pull-request roadmap for migrating CoopFinance from legacy Flask + raw MySQL to **FastAPI + SQLAlchemy 2.0 + React 19 / TypeScript**.
> **Predecessor Document:** [`docs/LEGACY_AUDIT.md`](./LEGACY_AUDIT.md)

---

## 1. Target Architecture

The legacy server-rendered monolith is replaced by a strictly typed, decoupled architecture with clear separation between HTTP transport, domain services, and ORM persistence.

```mermaid
flowchart LR
    SPA["React 19 + TypeScript SPA (Vite + Vanilla CSS)"]
    API["FastAPI v1 Routers (JWT Auth + RBAC)"]
    SVC["Service Layer (Amortization, Atomic Loans, Reminders)"]
    ORM["SQLAlchemy 2.0 ORM (Typed Models + Transactions)"]
    DB["SQLite (Dev/Test) / MySQL 8 (Prod)"]

    SPA -->|"HTTPS / JSON + Bearer JWT"| API
    API -->|"Pydantic v2 Schemas"| SVC
    SVC -->|"Session Context"| ORM
    ORM -->|"Parameterized Queries"| DB
```

### Key Architectural Upgrades

| Concern | Legacy Implementation | Modern Target |
| --- | --- | --- |
| **SQL Safety (`SEC-01`)** | Raw `.format()` string interpolation | SQLAlchemy 2.0 parameterized ORM statements exclusively |
| **CSRF & Destructive Verbs (`SEC-02`)** | `GET /admin/delete/<id>`, `csrf.init_app` inside `__main__` | Stateless `Authorization: Bearer <JWT>` + strict `DELETE /api/v1/admin/users/{user_id}` |
| **Auth & Roles (`SEC-03`)** | Boolean mutation on `User.password`; omitted `id_rol` | Separate `password_hash` (PBKDF2/bcrypt via `passlib`/`argon2` or `werkzeug`) + explicit `id_rol` in all schemas and `UserResponse` |
| **Loan Math (`BUG-01`)** | `(monto * tasa_interes * plazo) / plazo` + `timedelta(days=31)` | French cooperative monthly amortization + exact calendar-month stepping (`add_months`) |
| **Reminders (`BUG-02`)** | Unreachable APScheduler after `app.run()` | FastAPI `lifespan` scheduler hook + admin API (`due-tomorrow` preview + explicit `send` trigger) + pluggable mail transport |
| **Atomicity & Config (`BUG-03`)** | Multi-commit loan insert + hard crash on missing `config.py` | Single DB transaction (`with session.begin():`) + Pydantic `BaseSettings` with safe env defaults |
| **Accessibility (`UX-01`)** | `#ffffff` on `#f0e70d` (`1.30:1`) | "Cooperative Ledger" CSS design tokens (every text/surface pair >= `6.4:1`) |

---

## 2. REST API Contract (`/api/v1`)

All endpoints return JSON. Protected routes require `Authorization: Bearer <token>`. Admin routes verify `current_user.id_rol == 1`, returning `401 Unauthorized` if unauthenticated and `403 Forbidden` if authenticated as a regular member (`id_rol == 2` / non-admin).

### 2.1 Endpoint Matrix

| Method & Path | Auth | Request Body / Params | Success | Error Codes | Legacy Mapping |
| --- | --- | --- | --- | --- | --- |
| `POST /api/v1/auth/register` | Public | `email`, `password`, `nombre`, `edad` (`>= 18` or `> 0`), `direccion`, `telefono` | `201 Created` (`UserResponse`) | `409 Conflict` (duplicate email), `422 Unprocessable Entity` | `POST /register` |
| `POST /api/v1/auth/login` | Public | `email`, `password` | `200 OK` (`{access_token, token_type: "bearer", user: UserResponse}`) | `401 Unauthorized` (uniform invalid credentials message), `422` | `POST /login` |
| `GET /api/v1/auth/me` | Member / Admin | — | `200 OK` (`UserResponse`) | `401 Unauthorized` | `load_user` / `/home` |
| `GET /api/v1/finances/summary` | Member / Admin | — | `200 OK` (`{total_ahorros, total_aportaciones, total_prestamos, prestamos_count}`) | `401 Unauthorized` | `GET /finanzas` totals |
| `GET /api/v1/finances/savings` | Member / Admin | — | `200 OK` (`SavingsRecord[]`) | `401 Unauthorized` | `GET /ahorros` |
| `GET /api/v1/finances/contributions` | Member / Admin | — | `200 OK` (`ContributionRecord[]`) | `401 Unauthorized` | `GET /aportaciones` |
| `GET /api/v1/finances/loans` | Member / Admin | — | `200 OK` (`LoanWithSchedule[]` including `cuotas[]` and `fecha_siguiente_pago`) | `401 Unauthorized` | `GET /prestamos` + `/finanzas` |
| `GET /api/v1/admin/users` | Admin (`id_rol == 1`) | Optional pagination (`skip`, `limit`) | `200 OK` (`AdminUserWithLoans[]`, includes `id_rol` and `prestamos[]`) | `401`, `403` | `GET /admin` |
| `POST /api/v1/admin/users` | Admin (`id_rol == 1`) | `email`, `password`, `nombre`, `edad`, `direccion`, `telefono`, optional `id_rol` (default `2` member) | `201 Created` (`UserResponse`) | `401`, `403`, `409 Conflict` (duplicate email), `422` | `POST /admin/create` |
| `PUT /api/v1/admin/users/{user_id}` | Admin (`id_rol == 1`) | `email`, `nombre`, `edad`, `direccion`, `telefono`, optional `id_rol` | `200 OK` (`UserResponse`) | `401`, `403`, `404 Not Found`, `409 Conflict` (email taken), `422` | `POST /admin/edit/<id>` |
| `DELETE /api/v1/admin/users/{user_id}` | Admin (`id_rol == 1`) | Path `user_id: int` | `204 No Content` | `400 Bad Request` (self-delete attempt), `401`, `403`, `404 Not Found` | `GET /admin/delete/<id>` |
| `POST /api/v1/admin/loans` | Admin (`id_rol == 1`) | `usuario_id`, `monto` (`> 0`), `tasa_interes` (`>= 0`), `plazo` (`>= 1`), `fecha_prestamo`, `fecha_pago_prestamo`, `tipo_cuenta` (`"Ahorros"` \| `"Aportaciones"`) | `201 Created` (`LoanWithSchedule`) | `401`, `403`, `404 Not Found` (unknown `usuario_id`), `422` | `POST /admin/add_prestamo` |
| `GET /api/v1/admin/reminders/due-tomorrow` | Admin (`id_rol == 1`) | Optional query `reference_date` (ISO date, defaults to today) | `200 OK` (`ReminderPreview[]`) | `401`, `403` | `ModelSendEmail` query |
| `POST /api/v1/admin/reminders/send` | Admin (`id_rol == 1`) | Optional body `{reference_date}` | `200 OK` (`{sent_count, skipped_count, recipients[]}`) | `401`, `403`, `502` (mail transport error) | `ModelSendEmail.send_reminder_emails` |

### 2.2 Key Contract Rules

- **No password leakage:** `password_hash` is never serialized in any Pydantic response schema.
- **Uniform login error:** Both unknown email and wrong password return `401` with `{"detail": "Invalid email or password"}` (fixes user enumeration).
- **Duplicate email handling:** Pre-check plus `IntegrityError` catch maps cleanly to `409 Conflict` on both `POST /api/v1/auth/register`, `POST /api/v1/admin/users`, and conflicting `PUT /api/v1/admin/users/{user_id}`.
- **`fecha_siguiente_pago`:** Computed per loan as the earliest `fecha_pago >= today` across `prestamos_cuotas`, or `None` if all installments are in the past (fixing the legacy permanent-installment-1 bug).
- **Atomic loan origination:** `POST /api/v1/admin/loans` inserts the `prestamos` row, all `plazo` rows in `prestamos_cuotas`, and the corresponding `ahorros` or `aportaciones` deposit within a **single SQLAlchemy transaction**. Any failure rolls back all three writes.
- **Self-delete guard:** `DELETE /api/v1/admin/users/{user_id}` rejects `user_id == current_user.usuario_id` with `400 Bad Request`.
- **Debug endpoint removal:** Legacy `/test-email` is removed completely; administrators inspect and trigger reminders exclusively through the authenticated `/api/v1/admin/reminders/*` endpoints.

---

## 3. SQLAlchemy 2.0 Database Schema Mapping

All table names are standardized to **lowercase snake_case** to eliminate MySQL case-sensitivity failures across Linux and Windows.

| Table Name | SQLAlchemy Class | Columns & Constraints | Relationships / Cascades |
| --- | --- | --- | --- |
| `usuarios` | `Usuario` | `usuario_id` (`Integer`, PK, autoincrement)<br>`email` (`String(255)`, **UNIQUE**, NOT NULL, indexed)<br>`contrasena` (`String(255)`, NOT NULL)<br>`id_rol` (`Integer`, NOT NULL, default `2`; `1` = admin, `2` = member)<br>`nombre` (`String(150)`, NOT NULL)<br>`edad` (`Integer`, NOT NULL)<br>`direccion` (`String(255)`, NOT NULL)<br>`telefono` (`String(50)`, NOT NULL) | `ahorros`, `aportaciones`, `prestamos`: `cascade="all, delete-orphan"`, `passive_deletes=True` |
| `ahorros` | `Ahorro` | `ahorro_id` (`Integer`, PK, autoincrement)<br>`usuario_id` (`Integer`, FK → `usuarios.usuario_id` `ON DELETE CASCADE`, NOT NULL, indexed)<br>`monto` (`Numeric(12, 2)`, NOT NULL, check `> 0`)<br>`fecha_ahorro` (`DateTime`, NOT NULL, default `utc_now`) | `usuario` (`back_populates="ahorros"`) |
| `aportaciones` | `Aportacion` | `aportacion_id` (`Integer`, PK, autoincrement)<br>`usuario_id` (`Integer`, FK → `usuarios.usuario_id` `ON DELETE CASCADE`, NOT NULL, indexed)<br>`monto` (`Numeric(12, 2)`, NOT NULL, check `> 0`)<br>`fecha_aportacion` (`DateTime`, NOT NULL, default `utc_now`) | `usuario` (`back_populates="aportaciones"`) |
| `prestamos` | `Prestamo` | `prestamo_id` (`Integer`, PK, autoincrement)<br>`usuario_id` (`Integer`, FK → `usuarios.usuario_id` `ON DELETE CASCADE`, NOT NULL, indexed)<br>`monto` (`Numeric(12, 2)`, NOT NULL, check `> 0`)<br>`tasa_interes` (`Numeric(6, 4)`, NOT NULL, check `>= 0` — annual percentage rate, e.g., `12.0000` = 12% APR)<br>`plazo` (`Integer`, NOT NULL, check `>= 1`)<br>`fecha_prestamo` (`Date`, NOT NULL)<br>`fecha_pago_prestamo` (`Date`, NOT NULL)<br>`tipo_cuenta` (`Enum("Ahorros", "Aportaciones", name="tipo_cuenta_enum", native_enum=False)`, NOT NULL) | `usuario` (`back_populates="prestamos"`)<br>`cuotas`: `cascade="all, delete-orphan"`, `order_by="PrestamoCuota.numero_cuota"` |
| `prestamos_cuotas` | `PrestamoCuota` | `cuota_id` (`Integer`, PK, autoincrement)<br>`prestamo_id` (`Integer`, FK → `prestamos.prestamo_id` `ON DELETE CASCADE`, NOT NULL, indexed)<br>`numero_cuota` (`Integer`, NOT NULL, check `>= 1`)<br>`fecha_pago` (`Date`, NOT NULL, indexed for reminder queries)<br>`monto_cuota` (`Numeric(12, 2)`, NOT NULL, check `>= 0`)<br>UniqueConstraint(`prestamo_id`, `numero_cuota`) | `prestamo` (`back_populates="cuotas"`) |

> **SQLite Compatibility:** Enabling `PRAGMA foreign_keys=ON` via a SQLAlchemy `connect` event listener ensures `ON DELETE CASCADE` executes identically in SQLite (dev/CI) and MySQL 8 (production). Using `native_enum=False` with a `CheckConstraint` keeps `tipo_cuenta` portable across both engines.

---

## 4. French Cooperative Monthly Amortization Specification

Fixes **`BUG-01`** (`models/ModelPrestamo.py:62,70`).

### 4.1 Inputs & Validation

- `monto` ($P$): loan principal, decimal / float strictly `> 0`.
- `tasa_interes`: **annual percentage rate (APR)**, `>= 0` (e.g., `12.0` means **12% APR**).
- `plazo` ($n$): number of monthly installments, integer `>= 1`.
- `fecha_pago_prestamo`: ISO date (`YYYY-MM-DD`) of installment `#1`.

### 4.2 Monthly Installment Formula

Convert APR to periodic monthly rate $r$:

$$r = \frac{\text{tasa\_interes}}{100 \times 12}$$

Compute the constant monthly payment `monto_cuota`:

- **Zero-interest case ($r = 0$):**
  $$\text{monto\_cuota} = \operatorname{round}\!\left(\frac{\text{monto}}{\text{plazo}},\ 2\right)$$
- **Interest-bearing case ($r > 0$):**
  $$\text{monto\_cuota} = \operatorname{round}\!\left(\text{monto} \cdot \frac{r (1 + r)^n}{(1 + r)^n - 1},\ 2\right)$$
  where $n = \text{plazo}$.

### 4.3 Calendar-Month Schedule Generation

Replace `timedelta(days=31)` with exact calendar-month advancement `add_months(base_date, offset)`:

```python
import calendar
from datetime import date

def add_months(base: date, months: int) -> date:
    month_index = base.month - 1 + months
    year = base.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(base.day, last_day))
```

For each installment `cuota` in `1..plazo`:

$$\text{fecha\_pago}(\text{cuota}) = \operatorname{add\_months}(\text{fecha\_pago\_prestamo},\ \text{cuota} - 1)$$

- **End-of-month clamping:** `2025-01-31` → `2025-01-31`, `2025-02-28`, `2025-03-31`, `2025-04-30`, …, `2025-12-31` (zero drift).
- **Leap-year safety:** `2024-01-31` → `2024-02-29` → `2024-03-31`.

### 4.4 Reference Verification Vector

Loan parameters: $P = 12{,}000.00$, $\text{APR} = 12.0\%$ ($r = 0.01$), $n = 12$, `fecha_pago_prestamo = 2025-01-31`.

| Metric | Legacy Formula (`tasa_interes=12`) | Legacy Formula (`tasa_interes=0.12`) | Target French Amortization |
| --- | --- | --- | --- |
| Monthly Payment (`monto_cuota`) | `$144,000.00` | `$1,440.00` | **`$1,066.19`** |
| Total Repaid (`12 × monto_cuota`) | `$1,728,000.00` | `$17,280.00` | **`$12,794.28`** |
| Implied Total Interest | `+$1,716,000.00` | `+$5,280.00` | **`$794.28`** |
| Installment #12 Due Date | `2026-01-07` (`+341` days, drifted) | `2026-01-07` | **`2025-12-31`** (exact month end) |

> **Optional Accounting Note:** For display schedules or ledger reconciliation, principal/interest splits per period can be derived dynamically ($I_k = B_{k-1} \cdot r$, $C_k = \text{PMT} - I_k$) with any final rounding residual (e.g., $-\$0.05$ on installment #12 in the example above) reconciled on the last installment without altering the persisted `monto_cuota` formula contract.

---

## 5. Frontend Design & Accessibility Migration ("Cooperative Ledger")

### 5.1 Frontend Stack

- **React 19 + TypeScript (`strict: true`) + Vite**
- **Vanilla CSS** using CSS custom properties (design tokens) — zero Bootstrap CDN dependency and zero missing Font Awesome icon fonts (use crisp inline SVG icons or Lucide).
- **Accessible routing & state:** Login, Register, Member Finance Dashboard (tabs with `role="tablist"`, `role="tab"`, `aria-selected`, `role="tabpanel"`, Arrow-key navigation, rendered `fecha_siguiente_pago`), and Admin Console (role badges showing `id_rol`, inline accessible edit forms with `<label>` associations, `<select>` for `tipo_cuenta`, explicit confirmation modal for `DELETE`, loan origination form with live French amortization preview, and reminders panel for `due-tomorrow` / `send`).
- **Semantic HTML:** `<html lang="es">`, `type="email"`/`tel`/`number`/`date` inputs with explicit labels and client/server validation messages, tabular lining numerals (`font-variant-numeric: tabular-nums`) on all monetary amounts.

### 5.2 "Cooperative Ledger" Design Tokens (Fixes `UX-01`)

Replaces every failing legacy color pair (including `#ffffff` on `#f0e70d` at `1.30:1`) with high-contrast cooperative banking tokens grounded in warm ledger paper, deep forest green, slate ink, muted brass, and crimson.

| Token | Value | Paired Foreground / Background | Verified WCAG 2.1 Ratio | Legacy Replacement |
| --- | --- | --- | --- | --- |
| `--color-canvas` | `#F6F4EE` | `--color-ink` `#18221D` on canvas | **14.85:1** (AAA) | `#f4f4f4` / `#f7f7f7` |
| `--color-surface` | `#FFFFFF` | `--color-ink` `#18221D` on surface | **16.34:1** (AAA) | `#fff` |
| `--color-ink-muted` | `#4A5A52` | `#4A5A52` on `#FFFFFF` / `#F6F4EE` | **7.30:1** / **6.64:1** (AA/AAA) | `#6c757d` (`4.38:1` fail) |
| `--color-primary` | `#0E4F37` | `#FFFFFF` on `#0E4F37` | **9.58:1** (AAA) | `#148936` (`4.51:1`), `#4CAF50` (`2.78:1`) |
| `--color-primary-hover` | `#166549` | `#FFFFFF` on `#166549` | **7.02:1** (AAA) | Missing hover rule |
| `--color-primary-tint` | `#E6F0EC` | `#0E4F37` on `#E6F0EC` (active tab) | **8.23:1** (AAA) | `#f0e70d` / `white` (**1.30:1**) |
| `--color-accent-bg` | `#F8E8B5` | `#5C4106` on `#F8E8B5` (brass highlight / badges) | **7.77:1** (AAA) | `#f0e70d` / `white` (**1.30:1**) |
| `--color-info-bg` | `#E9F1F8` | `#1F4E79` on `#E9F1F8` (contributions accent) | **7.59:1** (AAA) | `#03A9F4` on white (`2.63:1`) |
| `--color-danger` | `#9E2A2B` | `#FFFFFF` on `#9E2A2B` (destructive button) | **7.45:1** (AAA) | `#f44336` (`3.68:1`), `#e83838` (`4.16:1`) |
| `--color-danger-tint` | `#FBEAEA` | `#9E2A2B` on `#FBEAEA` (error alert) | **6.40:1** (AA+) | Bootstrap `alert-primary` |

Additional rules: visible `:focus-visible` outlines (`2px solid #0E4F37`, `outline-offset: 2px`), minimum `44×44px` interactive tap targets, and responsive stacking below `768px`.

---

## 6. Phased PR Roadmap

```mermaid
flowchart LR
    PR1["PR #1: Legacy Baseline (Merged)"]
    PR2["PR #2: Architect Docs (Audit + Plan)"]
    PR3["PR #3: Legacy Characterization Tests"]
    PR4["PR #4: FastAPI Backend + Review Loop"]
    PR5["PR #5: React 19 / TS Frontend + Review Loop"]
    PR6["PR #6: Standalone swarm/ Orchestrator & CI"]

    PR1 --> PR2 --> PR3 --> PR4 --> PR5 --> PR6
```

| PR | Branch / Milestone | Deliverables | Exit Criteria / Quality Gate |
| --- | --- | --- | --- |
| **PR #1** | `01-legacy-baseline` *(merged as `74812f5`)* | Unmodified baseline Flask + MySQL repository import | Historical reference preserved intact |
| **PR #2** | `02-architect-docs` | `docs/LEGACY_AUDIT.md`, `docs/MIGRATION_PLAN.md` | All routes, DAOs, entities, templates, ERD, 7 verified defects, API contract, math spec, and design tokens documented |
| **PR #3** | `03-legacy-characterization` | Characterization test suite documenting current legacy defect behaviors (`BUG-01` math/drift, `SEC-01` SQLi pattern, `SEC-02` GET delete, `SEC-03` password bool) | Pytest characterization suite green against isolated fakes/fixtures; no edits to legacy code |
| **PR #4** | `04-fastapi-backend` | `backend/`: FastAPI app, SQLAlchemy 2.0 ORM, Pydantic v2 schemas, JWT RBAC, French amortization service, atomic loan service, reminders service + lifespan scheduler, pytest suite, adversarial review loop fixes | 100% `/api/v1` contract covered; `ruff` + `pytest` passing; zero SQL string interpolation; self-delete/duplicate-email/rollback tests green |
| **PR #5** | `05-react-frontend` | `frontend/`: React 19 + TypeScript (strict) + Vite + Vanilla CSS "Cooperative Ledger" SPA, auth flows, tabbed finance ledger with `fecha_siguiente_pago`, admin console with confirmation modals & loan preview, reminders panel, adversarial review loop fixes | `tsc --noEmit` + `vite build` clean; WCAG AA verified on every token/state; ARIA tabs & keyboard nav tested |
| **PR #6** | `06-swarm-orchestrator-ci` | Standalone `swarm/` orchestrator tooling, GitHub Actions CI running backend lint/tests + frontend typecheck/build, updated `README.md` with architecture & verification matrix | CI green end-to-end on clean checkout |
