"""Typed Pydantic v2 state models for the 4-agent refactoring swarm."""

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["critical", "high", "medium", "low"]
RunStatus = Literal["in_progress", "approved", "aborted_max_retries"]


class DefectFinding(BaseModel):
    """A defect discovered during architectural auditing of the legacy codebase."""

    id: str
    category: str
    severity: Severity
    summary: str
    locations: list[str] = Field(default_factory=list)
    remediation: str = ""


class MigrationPlan(BaseModel):
    """Structured modernization plan emitted by the Architect agent."""

    target_stack: list[str] = Field(default_factory=list)
    phases: list[str] = Field(default_factory=list)
    defects: list[DefectFinding] = Field(default_factory=list)
    notes: str = ""


class TestRunResult(BaseModel):
    """Outcome of a verification subprocess gate executed by the PR Reviewer."""

    command: str
    exit_code: int
    passed: bool
    output_tail: str = ""
    duration_seconds: float = 0.0


class StaticScanFinding(BaseModel):
    """Finding emitted by deterministic AST/regex security scanners."""

    rule_id: str
    severity: Severity
    file_path: str
    line_number: int
    snippet: str
    message: str


class ReviewVerdict(BaseModel):
    """Structured approval or rejection decision from PRReviewerAgent."""

    approved: bool
    summary: str
    blocking_issues: list[str] = Field(default_factory=list)
    static_findings: list[StaticScanFinding] = Field(default_factory=list)
    test_result: TestRunResult | None = None
    inline_comments: list[str] = Field(default_factory=list)


class RefactorAttempt(BaseModel):
    """Single implementation or retry iteration executed by RefactorAgent."""

    attempt_number: int
    summary: str
    diff_excerpt: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    compressed_retry: bool = False
    commit_sha: str | None = None
    review_verdict: ReviewVerdict | None = None


class SwarmRunTranscript(BaseModel):
    """Complete audit trail for a single orchestrator run."""

    run_id: str
    repo_path: str
    provider: str
    replay_mode: bool
    status: RunStatus = "in_progress"
    max_retries: int = 3
    migration_plan: MigrationPlan | None = None
    test_plan: list[str] = Field(default_factory=list)
    attempts: list[RefactorAttempt] = Field(default_factory=list)
    total_tokens_used: int = 0
    estimated_cost_usd: float = 0.0
    static_scan_comparison: dict[str, int] = Field(default_factory=dict)
    commit_refs: list[str] = Field(default_factory=list)
