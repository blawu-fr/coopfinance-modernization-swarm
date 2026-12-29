"""RefactorAgent: proposes initial refactors and diff-compressed retry fixes."""

from swarm.budget import ContextBudget, build_retry_prompt
from swarm.llm import LLMProvider
from swarm.state import MigrationPlan, RefactorAttempt, ReviewVerdict

REFACTOR_SYSTEM_PROMPT = (
    "You are Refactor-Agent, a full-stack modernization engineer. "
    "Return ONLY a JSON object with keys: 'summary' (str), 'diff_excerpt' (str), "
    "and optional 'commit_sha' (str | null). Keep diffs minimal, strictly typed, "
    "parameterized, and compliant with every reviewer blocking issue."
)


class RefactorAgent:
    """Produces implementation attempts, compressing retries to diff + reviewer feedback."""

    def __init__(self, provider: LLMProvider, budget: ContextBudget) -> None:
        self.provider = provider
        self.budget = budget

    def propose_refactor(
        self,
        migration_plan: MigrationPlan,
        test_plan: list[str],
        attempt_number: int,
        previous_diff: str = "",
        previous_verdict: ReviewVerdict | None = None,
    ) -> RefactorAttempt:
        """Generate Attempt 1 from the plan/tests, or a diff-only compressed retry."""
        from swarm.agents import extract_json_object

        compressed_retry = attempt_number > 1 and previous_verdict is not None
        if compressed_retry and previous_verdict is not None:
            user_prompt = build_retry_prompt(previous_diff, previous_verdict)
        else:
            tests_block = "\n".join(f"- {item}" for item in test_plan)
            user_prompt = (
                "Implement Attempt 1 according to this migration plan and test contract:\n\n"
                f"Target Stack: {', '.join(migration_plan.target_stack)}\n"
                f"Defects to Resolve: {', '.join(d.id for d in migration_plan.defects)}\n\n"
                f"Test Contract:\n{tests_block}"
            )

        raw_response = self.provider.complete(
            REFACTOR_SYSTEM_PROMPT,
            user_prompt,
            role="refactor",
        )
        prompt_tokens, completion_tokens = self.budget.record(
            f"{REFACTOR_SYSTEM_PROMPT}\n{user_prompt}",
            raw_response,
            role="refactor",
        )
        data = extract_json_object(raw_response)
        commit_sha = data.get("commit_sha")
        return RefactorAttempt(
            attempt_number=attempt_number,
            summary=str(data.get("summary", f"Refactor attempt {attempt_number}")),
            diff_excerpt=str(data.get("diff_excerpt", "")),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            compressed_retry=compressed_retry,
            commit_sha=str(commit_sha) if commit_sha is not None else None,
        )
