"""Role-specialized agents for the 4-agent refactoring swarm."""

import json
import re
from typing import Any

from swarm.agents.architect import ArchitectAgent
from swarm.agents.refactor import RefactorAgent
from swarm.agents.reviewer import (
    PRReviewerAgent,
    run_verification_command,
    scan_destructive_get_routes,
    scan_directory,
    scan_hardcoded_credentials,
    scan_sql_string_formatting,
)
from swarm.agents.test_writer import TestWriterAgent

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object directly or extract the first fenced JSON object block."""
    stripped = raw_text.strip()
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    match = _JSON_FENCE_RE.search(stripped)
    if match:
        parsed = json.loads(match.group(1))
        if isinstance(parsed, dict):
            return parsed

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(stripped[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Agent response did not contain a valid JSON object.")


__all__ = [
    "ArchitectAgent",
    "PRReviewerAgent",
    "RefactorAgent",
    "TestWriterAgent",
    "extract_json_object",
    "run_verification_command",
    "scan_destructive_get_routes",
    "scan_directory",
    "scan_hardcoded_credentials",
    "scan_sql_string_formatting",
]
