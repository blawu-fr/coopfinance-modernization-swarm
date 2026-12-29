"""Standalone unit and integration tests for the 4-agent swarm orchestrator."""

import json
import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from swarm.agents.reviewer import (
    scan_destructive_get_routes,
    scan_directory,
    scan_hardcoded_credentials,
    scan_sql_string_formatting,
)
from swarm.budget import (
    BudgetExceededError,
    ContextBudget,
    build_retry_prompt,
    estimate_tokens,
    summarize_python_repo,
)
from swarm.orchestrator import SwarmOrchestrator
from swarm.state import (
    ReviewVerdict,
    StaticScanFinding,
    SwarmRunTranscript,
)
from swarm.state import (
    TestRunResult as GateRunResult,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class ScriptedLLMProvider:
    """Deterministic fake LLMProvider that records prompts and runs optional side effects."""

    name = "scripted"

    def __init__(
        self,
        responses: dict[str, list[dict[str, object] | str]],
        hooks: dict[tuple[str, int], Callable[[str], None]] | None = None,
    ) -> None:
        self._responses = responses
        self._hooks = hooks or {}
        self._cursors: dict[str, int] = {}
        self.calls: list[tuple[str, str, str]] = []

    def complete(self, system_prompt: str, user_prompt: str, role: str) -> str:
        self.calls.append((role, system_prompt, user_prompt))
        role_entries = self._responses[role]
        cursor = self._cursors.get(role, 0)
        self._cursors[role] = cursor + 1

        hook = self._hooks.get((role, cursor))
        if hook is not None:
            hook(user_prompt)

        entry = role_entries[min(cursor, len(role_entries) - 1)]
        if isinstance(entry, str):
            return entry
        return json.dumps(entry)


def _sample_architect_payload() -> dict[str, object]:
    return {
        "target_stack": ["FastAPI", "SQLAlchemy 2.0", "Pydantic v2"],
        "phases": ["Audit legacy code", "Write tests", "Refactor and verify"],
        "defects": [
            {
                "id": "SEC-01",
                "category": "Security",
                "severity": "critical",
                "summary": "SQL string formatting in query helper.",
                "locations": ["service.py:4"],
                "remediation": "Use bound parameters or ORM queries.",
            }
        ],
        "notes": "Scripted plan for orchestrator test.",
    }


def _sample_test_writer_payload() -> dict[str, object]:
    return {
        "test_plan": [
            "Reject SQL string formatting in service.py.",
            "Verify parameterized query passes gate.",
        ]
    }


def test_orchestrator_rejects_then_approves_on_retry(tmp_path: Path) -> None:
    """Reviewer rejects Attempt 1 on scan+gate failure and routes feedback to Attempt 2."""
    service_file = tmp_path / "service.py"
    service_file.write_text(
        "def get_user(user_id: int) -> str:\n    return str(user_id)\n",
        encoding="utf-8",
    )

    def write_vulnerable_code(_prompt: str) -> None:
        service_file.write_text(
            "def fetch_user(cursor, user_id: str) -> None:\n"
            '    query = f"SELECT * FROM users WHERE id = {user_id}"\n'
            "    cursor.execute(query)\n",
            encoding="utf-8",
        )

    def write_clean_code(_prompt: str) -> None:
        service_file.write_text(
            "def fetch_user(session, user_id: int):\n"
            "    return session.execute(select(User).where(User.id == user_id))\n",
            encoding="utf-8",
        )

    verify_cmd = shlex.join(
        [
            sys.executable,
            "-c",
            (
                "from pathlib import Path; "
                "src = Path('service.py').read_text(encoding='utf-8'); "
                "assert 'select(User)' in src and 'SELECT * FROM users' not in src"
            ),
        ]
    )

    provider = ScriptedLLMProvider(
        responses={
            "architect": [_sample_architect_payload()],
            "test_writer": [_sample_test_writer_payload()],
            "refactor": [
                {
                    "summary": "Attempt 1 introduces f-string SQL query.",
                    "diff_excerpt": (
                        "--- a/service.py\n+++ b/service.py\n"
                        '+    query = f"SELECT * FROM users WHERE id = {user_id}"'
                    ),
                    "commit_sha": "111aaaa",
                },
                {
                    "summary": "Attempt 2 replaces query with parameterized ORM call.",
                    "diff_excerpt": (
                        "--- a/service.py\n+++ b/service.py\n"
                        "+    return session.execute(select(User).where(User.id == user_id))"
                    ),
                    "commit_sha": "222bbbb",
                },
            ],
            "reviewer": [
                # Deliberately return approved=True to verify deterministic gates override the LLM.
                {
                    "approved": True,
                    "summary": "LLM thought attempt 1 looked fine.",
                    "blocking_issues": [],
                    "inline_comments": ["Check query parameterization."],
                },
                {
                    "approved": True,
                    "summary": "All static checks and verification gates passed.",
                    "blocking_issues": [],
                    "inline_comments": ["LGTM"],
                },
            ],
        },
        hooks={
            ("refactor", 0): write_vulnerable_code,
            ("refactor", 1): write_clean_code,
        },
    )

    orchestrator = SwarmOrchestrator(provider=provider, max_retries=3)
    transcript = orchestrator.run(
        repo_path=tmp_path,
        replay_mode=False,
        verification_commands=[verify_cmd],
    )

    assert transcript.status == "approved"
    assert len(transcript.attempts) == 2

    attempt_1, attempt_2 = transcript.attempts
    assert attempt_1.compressed_retry is False
    assert attempt_1.review_verdict is not None
    assert attempt_1.review_verdict.approved is False
    assert any(f.rule_id == "SEC-SQLI-FORMAT" for f in attempt_1.review_verdict.static_findings)
    assert attempt_1.review_verdict.test_result is not None
    assert attempt_1.review_verdict.test_result.passed is False
    assert any(
        "Static security scan reported 1 finding(s)." in issue
        for issue in attempt_1.review_verdict.blocking_issues
    )
    assert any(
        "Verification command failed" in issue
        for issue in attempt_1.review_verdict.blocking_issues
    )

    # Confirm build_retry_prompt routed Attempt 1's diff and blocking feedback to RefactorAgent.
    refactor_calls = [prompt for role, _sys, prompt in provider.calls if role == "refactor"]
    assert len(refactor_calls) == 2
    retry_prompt = refactor_calls[1]
    assert "RETRY INSTRUCTIONS (diff-only compressed context):" in retry_prompt
    assert "Blocking Issues:" in retry_prompt
    assert "Static Security Findings:" in retry_prompt
    assert "SEC-SQLI-FORMAT" in retry_prompt
    assert "Failing Verification Gate" in retry_prompt
    assert 'query = f"SELECT * FROM users WHERE id = {user_id}"' in retry_prompt

    assert attempt_2.compressed_retry is True
    assert attempt_2.review_verdict is not None
    assert attempt_2.review_verdict.approved is True
    assert attempt_2.review_verdict.static_findings == []
    assert attempt_2.review_verdict.test_result is not None
    assert attempt_2.review_verdict.test_result.passed is True
    assert transcript.total_tokens_used > 0


def test_orchestrator_aborts_when_max_retries_exhausted(tmp_path: Path) -> None:
    """Orchestrator stops after max_retries and marks run aborted_max_retries."""
    (tmp_path / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    failing_cmd = shlex.join([sys.executable, "-c", "print('boom'); raise SystemExit(1)"])

    provider = ScriptedLLMProvider(
        responses={
            "architect": [_sample_architect_payload()],
            "test_writer": [_sample_test_writer_payload()],
            "refactor": [
                {
                    "summary": "Broken attempt that never fixes the test gate.",
                    "diff_excerpt": "--- a/app.py\n+++ b/app.py\n+VALUE = 2",
                }
            ],
            "reviewer": [
                {
                    "approved": False,
                    "summary": "Verification gate still failing.",
                    "blocking_issues": ["Gate did not exit 0."],
                    "inline_comments": [],
                }
            ],
        }
    )

    max_retries = 2
    orchestrator = SwarmOrchestrator(provider=provider, max_retries=max_retries)
    transcript = orchestrator.run(
        repo_path=tmp_path,
        replay_mode=False,
        verification_commands=[failing_cmd],
    )

    assert transcript.status == "aborted_max_retries"
    assert transcript.max_retries == max_retries
    assert len(transcript.attempts) == max_retries
    assert transcript.attempts[0].compressed_retry is False
    assert transcript.attempts[1].compressed_retry is True
    for attempt in transcript.attempts:
        assert attempt.review_verdict is not None
        assert attempt.review_verdict.approved is False
        assert attempt.review_verdict.test_result is not None
        assert attempt.review_verdict.test_result.passed is False
        assert attempt.review_verdict.test_result.exit_code == 1


def test_static_scanners_detect_legacy_defects_and_ignore_clean_code(tmp_path: Path) -> None:
    """Static scanners catch SQLi, destructive GET, and secrets with zero clean false positives."""
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()

    sqli_file = bad_dir / "sqli.py"
    sqli_file.write_text(
        "def find_user(cur, email: str, loan_id: int) -> None:\n"
        "    q1 = \"SELECT * FROM usuarios WHERE email = '{}'\".format(email)\n"
        '    q2 = f"DELETE FROM prestamos WHERE id = {loan_id}"\n'
        "    cur.execute(q1)\n"
        "    cur.execute(q2)\n",
        encoding="utf-8",
    )

    route_file = bad_dir / "routes.py"
    route_file.write_text(
        "@app.route('/admin/delete/<int:id>')\n"
        "def remove_member(id: int) -> str:\n"
        "    return str(id)\n",
        encoding="utf-8",
    )

    cred_file = bad_dir / "secrets.py"
    raw_secret = "super_real_prod_value_987"
    cred_file.write_text(
        f'MYSQL_PASSWORD = "{raw_secret}"\n',
        encoding="utf-8",
    )

    clean_file = tmp_path / "clean.py"
    clean_file.write_text(
        "import os\n"
        "from sqlalchemy import select\n"
        "\n"
        'TEST_PASSWORD = "unit_test_only_value_123"\n'
        'SECRET_KEY = "change-me-in-production"\n'
        'DB_PASSWORD = os.environ.get("DB_PASSWORD", "")\n'
        "\n"
        "def get_user(session, email: str):\n"
        '    label = "User profile for {}".format(email)\n'
        "    note = f'Loaded record {email}'\n"
        "    return session.execute(select(User).where(User.email == email)), label, note\n"
        "\n"
        "@router.delete('/admin/users/{user_id}')\n"
        "def delete_user(user_id: int) -> dict[str, int]:\n"
        "    return {'deleted': user_id}\n"
        "\n"
        "@router.get('/admin/users/{user_id}')\n"
        "def get_user_endpoint(user_id: int) -> dict[str, int]:\n"
        "    return {'id': user_id}\n",
        encoding="utf-8",
    )

    sqli_findings = scan_sql_string_formatting(sqli_file)
    assert len(sqli_findings) == 2
    assert {f.rule_id for f in sqli_findings} == {"SEC-SQLI-FORMAT"}
    assert [f.line_number for f in sqli_findings] == [2, 3]
    assert all(f.severity == "critical" for f in sqli_findings)

    route_findings = scan_destructive_get_routes(route_file)
    assert len(route_findings) == 1
    assert route_findings[0].rule_id == "SEC-DESTRUCTIVE-GET"
    assert route_findings[0].severity == "critical"
    assert route_findings[0].line_number == 1

    cred_findings = scan_hardcoded_credentials(cred_file)
    assert len(cred_findings) == 1
    assert cred_findings[0].rule_id == "SEC-HARDCODED-CRED"
    assert cred_findings[0].severity == "high"
    assert raw_secret not in cred_findings[0].snippet
    assert "<redacted>" in cred_findings[0].snippet

    combined = scan_directory(bad_dir)
    assert len(combined) == 4
    assert {f.rule_id for f in combined} == {
        "SEC-SQLI-FORMAT",
        "SEC-DESTRUCTIVE-GET",
        "SEC-HARDCODED-CRED",
    }

    assert scan_sql_string_formatting(clean_file) == []
    assert scan_destructive_get_routes(clean_file) == []
    assert scan_hardcoded_credentials(clean_file) == []
    assert scan_directory(clean_file) == []


def test_static_scan_real_repo_legacy_vs_modern() -> None:
    """Real repository scans prove defect elimination from legacy_flask/ to backend/."""
    legacy_dir = REPO_ROOT / "legacy_flask"
    backend_dir = REPO_ROOT / "backend"

    legacy_sqli = scan_sql_string_formatting(legacy_dir)
    legacy_destructive = scan_destructive_get_routes(legacy_dir)
    modern_sqli = scan_sql_string_formatting(backend_dir)
    modern_destructive = scan_destructive_get_routes(backend_dir)

    assert len(legacy_sqli) >= 11
    assert len(legacy_destructive) >= 1
    assert len(modern_sqli) == 0
    assert len(modern_destructive) == 0


def test_context_budget_ast_summary_and_exceeded(tmp_path: Path) -> None:
    """AST summary compresses source, retry prompts preserve blockers, and budget enforces cap."""
    module_file = tmp_path / "sample_app.py"
    raw_source = (
        '"""Sample module with verbose implementation bodies."""\n'
        "\n"
        "class LoanCalculator:\n"
        "    def compute(self, amount: float, rate: float, term: int) -> float:\n"
        '        """Compute monthly installment."""\n'
        + ("        internal_step_marker = amount * (1.0 + rate)\n" * 20)
        + "        return internal_step_marker / term\n"
        "\n"
        "@app.route('/loans/<int:loan_id>')\n"
        "@login_required\n"
        "async def get_loan(loan_id: int) -> dict[str, int]:\n"
        "    payload = {'loan_id': loan_id}\n"
        "    return payload\n"
    )
    module_file.write_text(raw_source, encoding="utf-8")

    # Ignored directory contents must not leak into the AST summary.
    ignored_dir = tmp_path / "__pycache__"
    ignored_dir.mkdir()
    (ignored_dir / "ignored_mod.py").write_text("def should_skip() -> None:\n    pass\n")

    summary = summarize_python_repo(tmp_path)
    assert "class LoanCalculator:" in summary
    assert "def compute(self, amount: float, rate: float, term: int) -> float" in summary
    assert "@app.route('/loans/<int:loan_id>')" in summary
    assert "@login_required" in summary
    assert "async def get_loan(loan_id: int) -> dict[str, int]" in summary
    assert "internal_step_marker" not in summary
    assert "should_skip" not in summary
    assert len(summary) < len(raw_source)

    verdict = ReviewVerdict(
        approved=False,
        summary="Fix SQLi and failing test.",
        blocking_issues=["Replace .format() SQL query", "Return 409 on duplicate email"],
        inline_comments=["Use bound parameters in ModelUser."],
        static_findings=[
            StaticScanFinding(
                rule_id="SEC-SQLI-FORMAT",
                severity="critical",
                file_path="models/ModelUser.py",
                line_number=11,
                snippet='sql = "SELECT * FROM users WHERE email = \'{}\'".format(email)',
                message="SQL query uses .format() interpolation.",
            )
        ],
        test_result=GateRunResult(
            command="pytest tests/",
            exit_code=1,
            passed=False,
            output_tail="1 failed, 10 passed",
        ),
    )
    long_diff = "+line\n" * 40
    retry_prompt = build_retry_prompt(long_diff, verdict, max_diff_chars=60)
    assert "Replace .format() SQL query" in retry_prompt
    assert "Return 409 on duplicate email" in retry_prompt
    assert "Use bound parameters in ModelUser." in retry_prompt
    assert "[SEC-SQLI-FORMAT] models/ModelUser.py:11" in retry_prompt
    assert "pytest tests/" in retry_prompt
    assert "1 failed, 10 passed" in retry_prompt
    assert "[diff truncated for retry budget]" in retry_prompt

    budget = ContextBudget(max_tokens=20)
    small_prompt = "a" * 20
    small_completion = "b" * 16
    assert budget.can_fit(small_prompt) is True
    p_tok, c_tok = budget.record(small_prompt, small_completion, role="architect")
    assert (p_tok, c_tok) == (estimate_tokens(small_prompt), estimate_tokens(small_completion))
    assert budget.used_tokens == p_tok + c_tok
    assert budget.remaining_tokens == 20 - budget.used_tokens
    assert budget.history == [("architect", p_tok, c_tok)]
    assert budget.estimated_cost_usd > 0

    oversized = "x" * 100
    assert budget.can_fit(oversized) is False
    previous_used = budget.used_tokens
    with pytest.raises(BudgetExceededError, match="exceed|max_tokens"):
        budget.record(oversized, role="refactor")
    assert budget.used_tokens == previous_used


def test_cli_replay_exits_zero_and_writes_json(tmp_path: Path) -> None:
    """CLI --replay exits 0, writes valid SwarmRunTranscript JSON, and prints expected summary."""
    venv_python = REPO_ROOT / ".venv" / "bin" / "python"
    python_exe = str(venv_python) if venv_python.exists() else sys.executable
    json_out = tmp_path / "replay_transcript.json"

    result = subprocess.run(
        [
            python_exe,
            "-m",
            "swarm.cli",
            "--replay",
            "--json-out",
            str(json_out),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert result.returncode == 0, f"stderr={result.stderr}\nstdout={result.stdout}"
    assert json_out.exists()

    transcript = SwarmRunTranscript.model_validate_json(json_out.read_text(encoding="utf-8"))
    assert transcript.status == "approved"
    assert transcript.replay_mode is True
    assert transcript.provider == "replay"
    assert len(transcript.attempts) == 2

    assert "11 -> 0" in result.stdout
    assert "CHANGES REQUESTED" in result.stdout
    assert "APPROVED" in result.stdout
