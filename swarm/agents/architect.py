"""ArchitectAgent: AST-summarizes the target repo and emits a MigrationPlan."""

from pathlib import Path

from swarm.budget import ContextBudget, summarize_python_repo
from swarm.llm import LLMProvider
from swarm.state import MigrationPlan

ARCHITECT_SYSTEM_PROMPT = (
    "You are Architect-Agent, a senior legacy-modernization architect. "
    "Analyze the provided AST repository summary and return ONLY a JSON object matching "
    "the MigrationPlan schema: target_stack (list[str]), phases (list[str]), "
    "defects (list[{id, category, severity, summary, locations, remediation}]), notes (str)."
)


class ArchitectAgent:
    """Scans a repository via AST signatures and drafts a structured migration plan."""

    def __init__(self, provider: LLMProvider, budget: ContextBudget) -> None:
        self.provider = provider
        self.budget = budget

    def analyze(
        self,
        repo_path: Path | str,
        max_files: int = 15,
        max_chars: int = 12_000,
    ) -> MigrationPlan:
        """Build an AST summary within ContextBudget and request a MigrationPlan."""
        from swarm.agents import extract_json_object

        ast_summary = summarize_python_repo(
            repo_path,
            max_files=max_files,
            max_chars=max_chars,
        )
        user_prompt = (
            "Audit the following Python repository summary and produce a prioritized "
            "defect catalog and phased migration plan:\n\n"
            f"{ast_summary}"
        )
        raw_response = self.provider.complete(
            ARCHITECT_SYSTEM_PROMPT,
            user_prompt,
            role="architect",
        )
        self.budget.record(
            f"{ARCHITECT_SYSTEM_PROMPT}\n{user_prompt}",
            raw_response,
            role="architect",
        )
        data = extract_json_object(raw_response)
        return MigrationPlan.model_validate(data)
