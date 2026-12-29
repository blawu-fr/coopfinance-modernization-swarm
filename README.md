# CoopFinance Modernization Swarm

**An autonomous 4-agent refactoring pipeline that audited, characterized, rewrote, adversarially reviewed, and migrated a vulnerable legacy Flask + raw MySQL monolith into FastAPI + SQLAlchemy 2.0 + React 19 / TypeScript — preserving every failed attempt and PR review rejection in Git history.**

[![CI](https://github.com/blawu-fr/coopfinance-modernization-swarm/actions/workflows/ci.yml/badge.svg)](https://github.com/blawu-fr/coopfinance-modernization-swarm/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React 19 + TypeScript](https://img.shields.io/badge/React_19-TypeScript_Strict-3178C6?logo=react&logoColor=white)
![License: MIT / Portfolio](https://img.shields.io/badge/License-MIT_%2F_Portfolio-0E4F37)

---

## Architecture Transformation

```mermaid
flowchart LR
    LEGACY["Legacy Flask Monolith (Raw MySQL + Jinja2)"]
    SWARM["4-Agent Refactoring Swarm (swarm/ Orchestrator)"]
    API["FastAPI + SQLAlchemy 2.0 (PyJWT + Pydantic v2)"]
    SPA["React 19 + TypeScript SPA (Vite + Vanilla CSS)"]

    LEGACY -->|"AST Audit + Characterization Tests"| SWARM
    SWARM -->|"Parameterized ORM + French Math"| API
    SWARM -->|"Cooperative Ledger Design (WCAG >= 6.4:1)"| SPA
    SPA -->|"REST /api/v1 + Bearer JWT"| API
```

## Swarm Orchestration State Machine

```mermaid
flowchart LR
    ARCH["Architect-Agent (AST Summary + Migration Plan)"]
    TEST["Test-Writer-Agent (Characterization + Contract Suite)"]
    REF["Refactor-Agent (Attempt 1 / Diff-Only Retry)"]
    REV["PR-Reviewer-Agent (Static Scans + Test Gates)"]
    MERGE["Approved PR Merge"]

    ARCH --> TEST
    TEST --> REF
    REF -->|"Diff + Test Output"| REV
    REV -->|"CHANGES REQUESTED (max_retries=3)"| REF
    REV -->|"APPROVED (0 Static Findings + Green Tests)"| MERGE
```

---

## Actual PR History & Bugs Caught Before Merge

Every agent phase ran on its own branch and pull request. Two separate Attempt 1 implementations were **blocked by `PR-Reviewer-Agent`** before being fixed with minimal diffs in Attempt 2.

| PR | Branch / Milestone | Key Commits | Outcome & Bugs Caught Before Merge |
| --- | --- | --- | --- |
| [`#1`](https://github.com/blawu-fr/coopfinance-modernization-swarm/pull/1) | `01-legacy-baseline` | `89fd9c0` (merge `74812f5`, `v0.1.0-legacy`) | Sanitized legacy Flask + MySQL baseline (34 files; personal email scrubbed; original private repo untouched). |
| [`#2`](https://github.com/blawu-fr/coopfinance-modernization-swarm/pull/2) | `02-architect-migration-plan` | `ebed6b5` (merge `159885f`) | `Architect-Agent`: `docs/LEGACY_AUDIT.md` & `docs/MIGRATION_PLAN.md` (15 routes, 5 DAOs, 7 primary defects, 15 secondary findings, 19/19 WCAG ratios verified). |
| [`#3`](https://github.com/blawu-fr/coopfinance-modernization-swarm/pull/3) | `03-legacy-characterization-tests` | `bf8f34a` (merge `436d87d`) | `Test-Writer-Agent`: `tests/legacy/` (`22 passed, 5 xfailed` strict proofs for `SEC-01`, `SEC-02`, `SEC-03`, `BUG-01a`, `BUG-01b`). |
| [`#4`](https://github.com/blawu-fr/coopfinance-modernization-swarm/pull/4) | `04-fastapi-backend-migration` | `a1d7d57` → `80bef6d` → `ab17a16` (merge `bbd82e9`) | **Attempt 1 rejected** (`6 failed, 29 passed`, 3 inline comments: `loan_service.py:23`, `auth.py:32`, `admin.py:143`). **Attempt 2 approved** (`57 passed, 5 xfailed`). |
| [`#5`](https://github.com/blawu-fr/coopfinance-modernization-swarm/pull/5) | `05-react-typescript-frontend` | `590c375` → `39d615b` → `e8c9041` → `438882f` (merge `409f0d0`) | Archived `legacy_flask/`. **Attempt 1 rejected** (`3 failed \| 3 passed`, 2 inline comments: `RouteGuards.tsx:45`, `amortization.ts:31`). **Attempt 2 approved** (`6 passed (6)`). |
| [`#6`](https://github.com/blawu-fr/coopfinance-modernization-swarm/pull/6) | `06-autonomous-swarm-orchestrator` | Current branch | Standalone Python `swarm/` orchestrator, `tests/swarm/`, `requirements-dev.txt`, GitHub Actions CI, `run_dev.sh`, and portfolio docs. |

See the complete chronological breakdown in [`docs/SWARM_EXECUTION_LOG.md`](./docs/SWARM_EXECUTION_LOG.md).

---

## Legacy vs. Modern Verification Matrix

| Defect ID | Legacy Flask (`legacy_flask/`) | Modern Stack (`backend/` + `frontend/`) | Verification |
| --- | --- | --- | --- |
| `SEC-01` | **11** `.format()` SQL injection queries across 4 DAOs (CWE-89) | **0** raw SQL string formatting — SQLAlchemy 2.0 parameterized ORM only | Live AST scanner in `python -m swarm.cli --replay` (`11 -> 0`) + `tests/backend/test_security_regressions.py` |
| `SEC-02` | Destructive `GET /admin/delete/<int:id>` + `csrf.init_app()` trapped in `__main__` | Stateless Bearer JWT + strict `DELETE /api/v1/admin/users/{user_id}` with confirmation modal | Live AST scanner (`1 -> 0`) + self-delete `400` guard |
| `SEC-03` | `User.password` mutated into `bool`; `id_rol` omitted in `get_all_users` | Separate Werkzeug PBKDF2 hash verification; explicit `id_rol` in all Pydantic/TS schemas + `AdminRoute` RBAC redirect | `tests/backend/test_auth_api.py` + `frontend/src/__tests__/App.test.tsx` |
| `BUG-01` | `(monto * tasa_interes * plazo) / plazo` (`$144,000.00` or `$1,440.00`/mo) + `timedelta(days=31)` drift | French cooperative amortization (**`$1,066.19`/mo** on `$12,000` at 12% APR / 12 mo) + exact calendar-month clamping + residual adjustment | Backend `loan_service.py` + frontend `amortization.ts` parity tests |
| `BUG-02` | APScheduler reminder call unreachable after blocking `app.run()` | FastAPI `lifespan` scheduler hook + authenticated `/api/v1/admin/reminders/*` endpoints | `backend/app/services/reminder_service.py` + API tests |
| `BUG-03` | Non-atomic multi-commit loan writes + import-time crash without `config.py` | Single atomic DB transaction with rollback + `pydantic-settings` safe env defaults | Atomic rollback tests in `tests/backend/test_admin_and_loans_api.py` |
| `UX-01` | `#ffffff` text on `#f0e70d` yellow tabs/buttons (**`1.30:1`** WCAG fail) | "Cooperative Ledger" Vanilla CSS design tokens (**`>= 6.40:1`** across all pairs; primary `#0E4F37` at `9.58:1`) | Verified token audit in `docs/MIGRATION_PLAN.md` |

---

## Why It Works on a Budget

Running multi-agent refactoring naively burns context windows by pasting entire repositories on every turn. The standalone `swarm/` orchestrator keeps token usage bounded and predictable through three mechanisms:

1. **AST Symbol Summarization (`swarm/budget.py`):** `summarize_python_repo()` parses Python ASTs to emit only route decorators, class headers, and function signatures — never dumping full file bodies into the Architect prompt.
2. **Diff-Only Retry Compression (`build_retry_prompt()`):** On `attempt > 1`, `RefactorAgent` receives only the previous unified diff, reviewer inline comments, static scanner findings, and failing test output tail — avoiding repeated context amplification.
3. **Scoped 10–15 File Slices & Explicit Budget Caps:** `ContextBudget` tracks cumulative input/output tokens (`len(text) // 4`) and estimated USD spend, raising `BudgetExceededError` before runaway loops occur, alongside a bounded `max_retries=3` termination guard (`status="aborted_max_retries"`).
4. **Zero-SDK REST Providers + Free Deterministic Replay:** `swarm/llm.py` calls Gemini, OpenAI, and Anthropic over plain `httpx` (no heavy vendor SDKs required), while `ReplayLLMProvider` replays real PR #1–#5 traces offline with zero API keys.

---

## 1-Minute Quickstart

### 1. Boot Full Stack Locally (FastAPI + React)

```bash
./run_dev.sh
```

- **Frontend SPA:** http://127.0.0.1:5173
- **FastAPI Docs:** http://127.0.0.1:8000/docs
- **Demo Accounts** (seeded idempotently by `backend.app.seed`):
  - **Admin:** `admin@coopfinance.do` / `AdminCoop2026!`
  - **Member (`Socio`):** `socio@coopfinance.do` / `SocioCoop2026!`

### 2. Run the Standalone 4-Agent Swarm (Zero API Keys Required)

```bash
# Deterministic replay of PRs #1-#5 + live static AST security scan (legacy_flask/ vs backend/)
python -m swarm.cli --replay

# Live mode against any Python repo (requires GEMINI_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY)
python -m swarm.cli --repo ./target-repo --provider gemini --max-retries 3 --json-out run.json
```

### 3. Run All Linters, Tests & Builds

```bash
ruff check backend/ swarm/ tests/
pytest -v
npm --prefix frontend run typecheck
npm --prefix frontend run test -- --run
npm --prefix frontend run build
```

---

## Repository Structure

```text
coopfinance-modernization-swarm/
├── legacy_flask/        # Unmodified historical Flask + raw MySQL monolith (archived in PR #5)
├── backend/             # FastAPI + SQLAlchemy 2.0 + Pydantic v2 + PyJWT API (PR #4)
├── frontend/            # React 19 + TypeScript (strict) + Vite + Vanilla CSS SPA (PR #5)
├── swarm/               # Standalone 4-agent orchestrator, AST budgeter, scanners & replay trace (PR #6)
├── tests/               # legacy/ characterization (PR #3), backend/ API suite (PR #4), swarm/ tests (PR #6)
├── docs/                # LEGACY_AUDIT.md, MIGRATION_PLAN.md (PR #2), SWARM_EXECUTION_LOG.md (PR #6)
├── .github/workflows/   # GitHub Actions CI pipeline
├── requirements-dev.txt # Unified Python dev/test dependencies
└── run_dev.sh           # One-command local launcher (seed + FastAPI + Vite)
```

---

## License

Released under the MIT License for educational and portfolio demonstration. Demo accounts and email addresses (`@coopfinance.do`, `@coopfinance.example.com`) are synthetic fixtures.
