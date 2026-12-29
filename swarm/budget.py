"""Token budgeting, AST repo summarization, and diff-only retry compression."""

import ast
from dataclasses import dataclass, field
from pathlib import Path

from swarm.state import ReviewVerdict

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".pytest_cache",
        ".ruff_cache",
        "dist",
    }
)

PROVIDER_PRICING_PER_1K_USD: dict[str, tuple[float, float]] = {
    "replay": (0.0, 0.0),
    "gemini": (0.00015, 0.00060),
    "openai": (0.00015, 0.00060),
    "anthropic": (0.00300, 0.01500),
}


class BudgetExceededError(RuntimeError):
    """Raised when a swarm invocation would exceed the configured token budget."""


def estimate_tokens(text: str) -> int:
    """Estimate token count using the lightweight 4-characters-per-token heuristic."""
    return len(text) // 4


@dataclass
class ContextBudget:
    """Tracks cumulative prompt/completion tokens and estimated USD spend."""

    max_tokens: int = 120_000
    input_cost_per_1k_usd: float = 0.00015
    output_cost_per_1k_usd: float = 0.00060
    used_tokens: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    history: list[tuple[str, int, int]] = field(default_factory=list)

    @property
    def estimated_cost_usd(self) -> float:
        """Compute rounded USD cost estimate from tracked input and output tokens."""
        input_cost = (self.input_tokens / 1000.0) * self.input_cost_per_1k_usd
        output_cost = (self.output_tokens / 1000.0) * self.output_cost_per_1k_usd
        return round(input_cost + output_cost, 6)

    @property
    def remaining_tokens(self) -> int:
        """Return non-negative remaining token allowance."""
        return max(0, self.max_tokens - self.used_tokens)

    def can_fit(self, text: str) -> bool:
        """Return True if the estimated token count of text fits in the remaining budget."""
        return self.used_tokens + estimate_tokens(text) <= self.max_tokens

    def record(
        self,
        prompt_text: str,
        completion_text: str = "",
        role: str = "agent",
    ) -> tuple[int, int]:
        """Record token usage for one prompt/completion exchange and enforce max_tokens."""
        prompt_tokens = estimate_tokens(prompt_text)
        completion_tokens = estimate_tokens(completion_text)
        projected = self.used_tokens + prompt_tokens + completion_tokens
        if projected > self.max_tokens:
            raise BudgetExceededError(
                f"Role '{role}' requires {prompt_tokens + completion_tokens} tokens "
                f"(projected {projected} > max_tokens {self.max_tokens})."
            )
        self.input_tokens += prompt_tokens
        self.output_tokens += completion_tokens
        self.used_tokens = projected
        self.history.append((role, prompt_tokens, completion_tokens))
        return prompt_tokens, completion_tokens


def _iter_python_files(repo_path: Path) -> list[Path]:
    files: list[Path] = []
    if not repo_path.exists():
        return files
    for path in sorted(repo_path.rglob("*.py")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        files.append(path)
    return files


def _format_decorator(decorator: ast.expr) -> str | None:
    if isinstance(decorator, ast.Call):
        func_src = ast.unparse(decorator.func)
        if func_src.endswith((".route", ".get", ".post", ".put", ".delete", ".patch")):
            args_preview = ", ".join(ast.unparse(arg) for arg in decorator.args[:1])
            return f"@{func_src}({args_preview})"
    elif isinstance(decorator, ast.Name) and decorator.id in {
        "login_required",
        "admin_required",
    }:
        return f"@{decorator.id}"
    return None


def _format_function_signature(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    indent: str = "",
) -> list[str]:
    lines: list[str] = []
    for dec in node.decorator_list:
        rendered = _format_decorator(dec)
        if rendered:
            lines.append(f"{indent}{rendered}")
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    args_src = ast.unparse(node.args)
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    lines.append(f"{indent}{prefix} {node.name}({args_src}){returns}")
    return lines


def summarize_python_repo(
    repo_path: Path | str,
    max_files: int = 30,
    max_chars: int = 16_000,
) -> str:
    """Summarize Python modules via AST signatures instead of dumping full file bodies."""
    root = Path(repo_path).resolve()
    py_files = _iter_python_files(root)
    if not py_files:
        return f"# AST Summary: {root.name} (0 Python files found)"

    chunks: list[str] = [f"# AST Summary: {root.name} ({len(py_files)} Python files scanned)"]
    total_chars = len(chunks[0])

    for index, file_path in enumerate(py_files):
        if index >= max_files:
            chunks.append(f"... ({len(py_files) - max_files} additional files omitted by max_files)")
            break

        rel_path = file_path.relative_to(root).as_posix()
        try:
            source = file_path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=rel_path)
        except SyntaxError as exc:
            chunks.append(f"## {rel_path} (syntax error at line {exc.lineno})")
            continue

        section_lines: list[str] = [f"## {rel_path}"]
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                bases = ", ".join(ast.unparse(base) for base in node.bases)
                base_suffix = f"({bases})" if bases else ""
                section_lines.append(f"class {node.name}{base_suffix}:")
                for member in node.body:
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        section_lines.extend(_format_function_signature(member, indent="  "))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                section_lines.extend(_format_function_signature(node))

        if len(section_lines) == 1:
            continue

        block = "\n".join(section_lines)
        if total_chars + len(block) + 1 > max_chars:
            chunks.append("... (AST summary truncated to respect max_chars budget)")
            break

        chunks.append(block)
        total_chars += len(block) + 1

    return "\n".join(chunks)


def build_retry_prompt(
    previous_diff: str,
    review_verdict: ReviewVerdict,
    max_diff_chars: int = 6_000,
) -> str:
    """Compress retry context to only the previous diff and reviewer verdict."""
    clipped_diff = previous_diff.strip()
    if len(clipped_diff) > max_diff_chars:
        clipped_diff = (
            clipped_diff[:max_diff_chars]
            + "\n... [diff truncated for retry budget]"
        )

    sections: list[str] = [
        "RETRY INSTRUCTIONS (diff-only compressed context):",
        f"Reviewer Summary: {review_verdict.summary}",
    ]

    if review_verdict.blocking_issues:
        issues = "\n".join(f"- {issue}" for issue in review_verdict.blocking_issues)
        sections.append(f"Blocking Issues:\n{issues}")

    if review_verdict.inline_comments:
        comments = "\n".join(f"- {comment}" for comment in review_verdict.inline_comments)
        sections.append(f"Inline Review Comments:\n{comments}")

    if review_verdict.static_findings:
        findings = "\n".join(
            f"- [{item.rule_id}] {item.file_path}:{item.line_number}: {item.message}"
            for item in review_verdict.static_findings
        )
        sections.append(f"Static Security Findings:\n{findings}")

    if review_verdict.test_result is not None and not review_verdict.test_result.passed:
        sections.append(
            f"Failing Verification Gate ({review_verdict.test_result.command}, "
            f"exit={review_verdict.test_result.exit_code}):\n"
            f"{review_verdict.test_result.output_tail}"
        )

    sections.append(f"Previous Attempt Diff:\n```diff\n{clipped_diff or '(empty diff)'}\n```")
    sections.append("Produce a minimal, targeted fix addressing every blocking issue above.")
    return "\n\n".join(sections)
