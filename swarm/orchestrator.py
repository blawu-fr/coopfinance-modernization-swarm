"""SwarmOrchestrator: coordinates Architect -> Test-Writer -> Refactor <-> PR Reviewer."""

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from swarm.agents.architect import ArchitectAgent
from swarm.agents.refactor import RefactorAgent
from swarm.agents.reviewer import PRReviewerAgent, scan_directory
from swarm.agents.test_writer import TestWriterAgent
from swarm.budget import PROVIDER_PRICING_PER_1K_USD, ContextBudget
from swarm.llm import LLMProvider, ReplayLLMProvider
from swarm.state import StaticScanFinding, SwarmRunTranscript


def _summarize_findings(findings: list[StaticScanFinding], prefix: str) -> dict[str, int]:
    return {
        f"{prefix}_total": len(findings),
        f"{prefix}_sqli": sum(1 for f in findings if f.rule_id == "SEC-SQLI-FORMAT"),
        f"{prefix}_destructive_get": sum(
            1 for f in findings if f.rule_id == "SEC-DESTRUCTIVE-GET"
        ),
        f"{prefix}_hardcoded_cred": sum(
            1 for f in findings if f.rule_id == "SEC-HARDCODED-CRED"
        ),
    }


class SwarmOrchestrator:
    """Executes the bounded 4-agent refactoring pipeline with full audit transcripts."""

    def __init__(
        self,
        provider: LLMProvider,
        max_retries: int = 3,
        max_tokens: int = 120_000,
    ) -> None:
        if max_retries < 1:
            raise ValueError("max_retries must be at least 1.")
        self.provider = provider
        self.max_retries = max_retries
        input_rate, output_rate = PROVIDER_PRICING_PER_1K_USD.get(
            provider.name,
            (0.001, 0.004),
        )
        self.budget = ContextBudget(
            max_tokens=max_tokens,
            input_cost_per_1k_usd=input_rate,
            output_cost_per_1k_usd=output_rate,
        )
        self.architect = ArchitectAgent(provider, self.budget)
        self.test_writer = TestWriterAgent(provider, self.budget)
        self.refactor = RefactorAgent(provider, self.budget)
        self.reviewer = PRReviewerAgent(provider, self.budget)

    def run(
        self,
        repo_path: Path | str,
        replay_mode: bool = False,
        verification_commands: Sequence[str] | None = None,
        timeout_seconds: int = 120,
    ) -> SwarmRunTranscript:
        """Run Architect -> Test-Writer -> Refactor <-> PR Reviewer until approved or exhausted."""
        target = Path(repo_path).resolve()
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        run_id = f"swarm-{self.provider.name}-{timestamp}"

        commit_refs: list[str] = []
        if isinstance(self.provider, ReplayLLMProvider):
            raw_refs = self.provider.trace_data.get("commit_refs", [])
            commit_refs = [str(ref) for ref in raw_refs]

        transcript = SwarmRunTranscript(
            run_id=run_id,
            repo_path=str(target),
            provider=self.provider.name,
            replay_mode=replay_mode,
            status="in_progress",
            max_retries=self.max_retries,
            commit_refs=commit_refs,
        )

        # In replay mode, scan legacy_flask/ and backend/ live to prove real defect reduction.
        scan_comparison: dict[str, int] = {}
        legacy_dir = target / "legacy_flask"
        backend_dir = target / "backend"
        if legacy_dir.exists():
            scan_comparison.update(_summarize_findings(scan_directory(legacy_dir), "legacy"))
        if backend_dir.exists():
            scan_comparison.update(_summarize_findings(scan_directory(backend_dir), "modern"))
        transcript.static_scan_comparison = scan_comparison

        # Phase 1: Architect audits target repo via AST summary.
        plan_source = legacy_dir if replay_mode and legacy_dir.exists() else target
        migration_plan = self.architect.analyze(plan_source)
        transcript.migration_plan = migration_plan

        # Phase 2: Test-Writer plans characterization and contract tests.
        test_plan = self.test_writer.plan_tests(migration_plan)
        transcript.test_plan = test_plan

        # Phase 3: Bounded Refactor <-> PR Reviewer feedback loop.
        previous_diff = ""
        previous_verdict = None
        approved = False

        for attempt_number in range(1, self.max_retries + 1):
            attempt = self.refactor.propose_refactor(
                migration_plan=migration_plan,
                test_plan=test_plan,
                attempt_number=attempt_number,
                previous_diff=previous_diff,
                previous_verdict=previous_verdict,
            )
            verdict = self.reviewer.review(
                attempt=attempt,
                target_dir=target,
                verification_commands=verification_commands,
                replay_mode=replay_mode,
                timeout_seconds=timeout_seconds,
            )
            attempt.review_verdict = verdict
            transcript.attempts.append(attempt)

            if verdict.approved:
                approved = True
                break

            previous_diff = attempt.diff_excerpt
            previous_verdict = verdict

        transcript.status = "approved" if approved else "aborted_max_retries"
        transcript.total_tokens_used = self.budget.used_tokens
        transcript.estimated_cost_usd = self.budget.estimated_cost_usd
        return transcript
