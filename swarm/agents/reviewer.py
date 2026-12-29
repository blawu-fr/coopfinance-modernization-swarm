"""PRReviewerAgent: deterministic AST/regex security scanners + subprocess gates."""

import ast
import re
import shlex
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path

from swarm.budget import IGNORED_DIRS, ContextBudget
from swarm.llm import LLMProvider
from swarm.state import RefactorAttempt, ReviewVerdict, StaticScanFinding, TestRunResult

REVIEWER_SYSTEM_PROMPT = (
    "You are PR-Reviewer-Agent, an adversarial security, correctness, and architecture reviewer. "
    "Return ONLY a JSON object matching: approved (bool), summary (str), "
    "blocking_issues (list[str]), inline_comments (list[str])."
)

_SQL_CLAUSE_RE = re.compile(
    r"\b(?:SELECT\b[\s\S]*?\bFROM\b"
    r"|INSERT\b[\s\S]*?\bINTO\b"
    r"|UPDATE\b[\s\S]*?\bSET\b"
    r"|DELETE\b[\s\S]*?\bFROM\b)",
    re.IGNORECASE,
)

_DESTRUCTIVE_SEGMENT_RE = re.compile(
    r"(?:^|/)(?:delete|remove|destroy|drop|purge)(?:/|$|_)",
    re.IGNORECASE,
)

_DESTRUCTIVE_FUNC_PREFIXES: tuple[str, ...] = (
    "delete_",
    "remove_",
    "destroy_",
    "drop_",
    "purge_",
)

_CRED_VAR_RE = re.compile(
    r"(?:^|_)(?:password|passwd|pwd|secret_key|api_key|access_token|"
    r"auth_token|client_secret|mail_password|db_password|mysql_password|jwt_secret)(?:$|_)",
    re.IGNORECASE,
)

_SAFE_VAR_PREFIXES: tuple[str, ...] = ("DEMO_", "TEST_", "MOCK_", "FAKE_", "SAMPLE_")

_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "dev-only",
    "change-in-production",
    "change-me",
    "changeme",
    "placeholder",
    "example",
    "your_",
    "your-",
    "ur secret",
    "ur_psswrd",
    "dummy",
    "sample",
    "<",
    "${",
    "***",
    "xxx",
)


def _iter_python_files(target_dir: Path) -> list[Path]:
    if target_dir.is_file() and target_dir.suffix == ".py":
        return [target_dir]
    if not target_dir.exists():
        return []
    files: list[Path] = []
    for path in sorted(target_dir.rglob("*.py")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        files.append(path)
    return files


def _rel_display(file_path: Path, root: Path) -> str:
    try:
        return file_path.relative_to(root).as_posix()
    except ValueError:
        return file_path.as_posix()


def _first_line(source_lines: list[str], line_number: int) -> str:
    if 1 <= line_number <= len(source_lines):
        return source_lines[line_number - 1].strip()[:140]
    return ""


def _is_sql_statement(text: str) -> bool:
    return bool(_SQL_CLAUSE_RE.search(text))


def scan_sql_string_formatting(target_dir: Path | str) -> list[StaticScanFinding]:
    """Detect .format() and f-string interpolation inside SQL DML statements."""
    root = Path(target_dir).resolve()
    findings: list[StaticScanFinding] = []

    for file_path in _iter_python_files(root):
        source = file_path.read_text(encoding="utf-8", errors="ignore")
        lines = source.splitlines()
        rel = _rel_display(file_path, root)
        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "format"
                and isinstance(node.func.value, ast.Constant)
                and isinstance(node.func.value.value, str)
                and _is_sql_statement(node.func.value.value)
            ):
                lineno = node.func.value.lineno
                findings.append(
                    StaticScanFinding(
                        rule_id="SEC-SQLI-FORMAT",
                        severity="critical",
                        file_path=rel,
                        line_number=lineno,
                        snippet=_first_line(lines, lineno),
                        message="SQL query uses .format() string interpolation; use bound parameters or ORM.",
                    )
                )
            elif isinstance(node, ast.JoinedStr):
                literal_parts = " ".join(
                    part.value
                    for part in node.values
                    if isinstance(part, ast.Constant) and isinstance(part.value, str)
                )
                has_formatted_expr = any(
                    isinstance(part, ast.FormattedValue) for part in node.values
                )
                if has_formatted_expr and _is_sql_statement(literal_parts):
                    lineno = node.lineno
                    findings.append(
                        StaticScanFinding(
                            rule_id="SEC-SQLI-FORMAT",
                            severity="critical",
                            file_path=rel,
                            line_number=lineno,
                            snippet=_first_line(lines, lineno),
                            message="SQL query uses f-string interpolation; use bound parameters or ORM.",
                        )
                    )

    return sorted(findings, key=lambda item: (item.file_path, item.line_number))


def _extract_route_methods(decorator: ast.Call) -> list[str]:
    for kw in decorator.keywords:
        if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple, ast.Set)):
            methods: list[str] = []
            for elt in kw.value.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    methods.append(elt.value.upper())
            return methods
    return ["GET"]


def scan_destructive_get_routes(target_dir: Path | str) -> list[StaticScanFinding]:
    """Detect destructive routes exposed via HTTP GET."""
    root = Path(target_dir).resolve()
    findings: list[StaticScanFinding] = []

    for file_path in _iter_python_files(root):
        source = file_path.read_text(encoding="utf-8", errors="ignore")
        lines = source.splitlines()
        rel = _rel_display(file_path, root)
        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)):
                    continue
                dec_name = dec.func.attr
                if dec_name not in {"route", "get"}:
                    continue
                route_path = ""
                if (
                    dec.args
                    and isinstance(dec.args[0], ast.Constant)
                    and isinstance(dec.args[0].value, str)
                ):
                    route_path = dec.args[0].value

                allows_get = dec_name == "get" or "GET" in _extract_route_methods(dec)
                if not allows_get:
                    continue

                is_destructive_path = bool(_DESTRUCTIVE_SEGMENT_RE.search(route_path))
                is_destructive_name = node.name.lower().startswith(_DESTRUCTIVE_FUNC_PREFIXES)
                if is_destructive_path or is_destructive_name:
                    findings.append(
                        StaticScanFinding(
                            rule_id="SEC-DESTRUCTIVE-GET",
                            severity="critical",
                            file_path=rel,
                            line_number=dec.lineno,
                            snippet=_first_line(lines, dec.lineno),
                            message=(
                                f"Destructive handler '{node.name}' ({route_path or 'unknown'}) "
                                "allows HTTP GET; use DELETE or POST with CSRF/JWT auth."
                            ),
                        )
                    )

    return sorted(findings, key=lambda item: (item.file_path, item.line_number))


def _is_placeholder_secret(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) < 6:
        return True
    lowered = stripped.lower()
    return any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


def _check_credential_assignment(
    var_name: str,
    value_node: ast.expr | None,
    lineno: int,
    rel: str,
) -> StaticScanFinding | None:
    if var_name.upper().startswith(_SAFE_VAR_PREFIXES):
        return None
    if not _CRED_VAR_RE.search(var_name):
        return None
    if not isinstance(value_node, ast.Constant) or not isinstance(value_node.value, str):
        return None
    if _is_placeholder_secret(value_node.value):
        return None
    return StaticScanFinding(
        rule_id="SEC-HARDCODED-CRED",
        severity="high",
        file_path=rel,
        line_number=lineno,
        snippet=f'{var_name} = "<redacted>"',
        message=f"Potential hardcoded credential assigned to '{var_name}'; load from environment.",
    )


def scan_hardcoded_credentials(target_dir: Path | str) -> list[StaticScanFinding]:
    """Detect non-placeholder literal credential assignments in Python source files."""
    root = Path(target_dir).resolve()
    findings: list[StaticScanFinding] = []

    for file_path in _iter_python_files(root):
        source = file_path.read_text(encoding="utf-8", errors="ignore")
        rel = _rel_display(file_path, root)
        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        finding = _check_credential_assignment(
                            target.id,
                            node.value,
                            node.lineno,
                            rel,
                        )
                        if finding is not None:
                            findings.append(finding)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                finding = _check_credential_assignment(
                    node.target.id,
                    node.value,
                    node.lineno,
                    rel,
                )
                if finding is not None:
                    findings.append(finding)

    return sorted(findings, key=lambda item: (item.file_path, item.line_number))


def scan_directory(target_dir: Path | str) -> list[StaticScanFinding]:
    """Run all deterministic static security scanners over target_dir."""
    findings = [
        *scan_sql_string_formatting(target_dir),
        *scan_destructive_get_routes(target_dir),
        *scan_hardcoded_credentials(target_dir),
    ]
    return sorted(findings, key=lambda item: (item.file_path, item.line_number, item.rule_id))


def run_verification_command(
    command: str | Sequence[str],
    cwd: Path | str,
    timeout_seconds: int = 120,
    tail_lines: int = 40,
) -> TestRunResult:
    """Execute a verification command safely without shell=True and return output tail."""
    cmd_args = shlex.split(command) if isinstance(command, str) else [str(c) for c in command]
    display_cmd = command if isinstance(command, str) else shlex.join(cmd_args)
    started = time.monotonic()
    try:
        completed = subprocess.run(
            cmd_args,
            cwd=str(cwd),
            shell=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        combined = f"{completed.stdout}\n{completed.stderr}".strip()
        tail = "\n".join(combined.splitlines()[-tail_lines:])
        return TestRunResult(
            command=display_cmd,
            exit_code=completed.returncode,
            passed=completed.returncode == 0,
            output_tail=tail,
            duration_seconds=round(time.monotonic() - started, 3),
        )
    except subprocess.TimeoutExpired as exc:
        partial_out = (exc.stdout or b"")
        partial_text = partial_out.decode("utf-8", errors="ignore") if isinstance(partial_out, bytes) else partial_out
        return TestRunResult(
            command=display_cmd,
            exit_code=-1,
            passed=False,
            output_tail=f"Timed out after {timeout_seconds}s.\n{partial_text[-800:]}".strip(),
            duration_seconds=round(time.monotonic() - started, 3),
        )
    except FileNotFoundError as exc:
        return TestRunResult(
            command=display_cmd,
            exit_code=127,
            passed=False,
            output_tail=str(exc),
            duration_seconds=round(time.monotonic() - started, 3),
        )


class PRReviewerAgent:
    """Combines static security scans, subprocess gates, and adversarial LLM review."""

    def __init__(self, provider: LLMProvider, budget: ContextBudget) -> None:
        self.provider = provider
        self.budget = budget

    def review(
        self,
        attempt: RefactorAttempt,
        target_dir: Path | str,
        verification_commands: Sequence[str] | None = None,
        replay_mode: bool = False,
        timeout_seconds: int = 120,
    ) -> ReviewVerdict:
        """Review a refactor attempt and enforce deterministic security/test gates."""
        from swarm.agents import extract_json_object

        static_findings: list[StaticScanFinding] = []
        test_result: TestRunResult | None = None

        if not replay_mode:
            static_findings = scan_directory(target_dir)
            if verification_commands:
                gate_results: list[TestRunResult] = []
                for cmd in verification_commands:
                    result = run_verification_command(
                        cmd,
                        cwd=target_dir,
                        timeout_seconds=timeout_seconds,
                    )
                    gate_results.append(result)
                    if not result.passed:
                        test_result = result
                        break
                if test_result is None:
                    last = gate_results[-1]
                    test_result = TestRunResult(
                        command=" && ".join(verification_commands),
                        exit_code=0,
                        passed=True,
                        output_tail=last.output_tail,
                        duration_seconds=round(sum(r.duration_seconds for r in gate_results), 3),
                    )

        user_prompt = (
            f"Review Attempt #{attempt.attempt_number}: {attempt.summary}\n\n"
            f"Diff:\n```diff\n{attempt.diff_excerpt}\n```\n\n"
            f"Static findings count: {len(static_findings)}\n"
            f"Test result passed: {test_result.passed if test_result is not None else 'skipped'}"
        )
        raw_response = self.provider.complete(
            REVIEWER_SYSTEM_PROMPT,
            user_prompt,
            role="reviewer",
        )
        self.budget.record(
            f"{REVIEWER_SYSTEM_PROMPT}\n{user_prompt}",
            raw_response,
            role="reviewer",
        )
        data = extract_json_object(raw_response)

        blocking_issues = [str(item) for item in data.get("blocking_issues", [])]
        inline_comments = [str(item) for item in data.get("inline_comments", [])]
        llm_approved = bool(data.get("approved", False))

        if static_findings:
            blocking_issues.append(
                f"Static security scan reported {len(static_findings)} finding(s)."
            )
        if test_result is not None and not test_result.passed:
            blocking_issues.append(
                f"Verification command failed: {test_result.command} (exit {test_result.exit_code})."
            )

        approved = llm_approved and not static_findings and (test_result is None or test_result.passed)

        parsed_test_result = test_result
        if parsed_test_result is None and isinstance(data.get("test_result"), dict):
            parsed_test_result = TestRunResult.model_validate(data["test_result"])

        return ReviewVerdict(
            approved=approved,
            summary=str(data.get("summary", "")),
            blocking_issues=blocking_issues,
            static_findings=static_findings,
            test_result=parsed_test_result,
            inline_comments=inline_comments,
        )
