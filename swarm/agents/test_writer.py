"""TestWriterAgent: produces characterization and contract test plans before refactoring."""

from swarm.budget import ContextBudget
from swarm.llm import LLMProvider
from swarm.state import MigrationPlan

TEST_WRITER_SYSTEM_PROMPT = (
    "You are Test-Writer-Agent, a QA and characterization testing engineer. "
    "Given the MigrationPlan, produce ONLY a JSON object with key 'test_plan' "
    "containing a list[str] of concrete characterization, contract, and security regression tests "
    "to execute before and after refactoring."
)


class TestWriterAgent:
    """Generates characterization and contract test plans grounded in the migration plan."""

    def __init__(self, provider: LLMProvider, budget: ContextBudget) -> None:
        self.provider = provider
        self.budget = budget

    def plan_tests(self, migration_plan: MigrationPlan) -> list[str]:
        """Request a structured test checklist from the LLM provider."""
        from swarm.agents import extract_json_object

        user_prompt = (
            "Create characterization and API/security regression tests for this MigrationPlan:\n\n"
            f"{migration_plan.model_dump_json(indent=2)}"
        )
        raw_response = self.provider.complete(
            TEST_WRITER_SYSTEM_PROMPT,
            user_prompt,
            role="test_writer",
        )
        self.budget.record(
            f"{TEST_WRITER_SYSTEM_PROMPT}\n{user_prompt}",
            raw_response,
            role="test_writer",
        )
        data = extract_json_object(raw_response)
        raw_items = data.get("test_plan", [])
        if not isinstance(raw_items, list):
            raise TypeError("TestWriterAgent response field 'test_plan' must be a list.")
        return [str(item) for item in raw_items]
