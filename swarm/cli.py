"""Command-line entrypoint for the standalone CoopFinance refactoring swarm."""

import argparse
from collections.abc import Sequence
from pathlib import Path

from swarm.llm import create_provider
from swarm.orchestrator import SwarmOrchestrator
from swarm.state import SwarmRunTranscript


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m swarm.cli",
        description=(
            "Run the 4-agent Legacy-to-Modern refactoring swarm in zero-key replay mode "
            "or against a live Gemini/OpenAI/Anthropic REST provider."
        ),
    )
    parser.add_argument(
        "--replay",
        action="store_true",
        help="Run the recorded CoopFinance PR #1-#5 trace with zero API keys and live static scans.",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Target repository directory (defaults to this repository root).",
    )
    parser.add_argument(
        "--provider",
        choices=("replay", "gemini", "openai", "anthropic"),
        default=None,
        help="LLM provider backend. Defaults to 'replay' when --replay is set.",
    )
    parser.add_argument(
        "--trace",
        type=Path,
        default=None,
        help="Optional custom replay trace JSON path.",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=3,
        help="Maximum Refactor <-> PR Reviewer iterations before aborting (default: 3).",
    )
    parser.add_argument(
        "--verify-cmd",
        action="append",
        default=[],
        help="Verification command to run in live reviewer mode (repeatable).",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write the full SwarmRunTranscript JSON.",
    )
    return parser


def format_transcript_report(transcript: SwarmRunTranscript) -> str:
    """Render a concise terminal summary of a completed swarm run."""
    lines: list[str] = [
        "=== CoopFinance 4-Agent Refactoring Swarm ===",
        f"Run ID      : {transcript.run_id}",
        f"Repository  : {transcript.repo_path}",
        f"Provider    : {transcript.provider} (replay_mode={transcript.replay_mode})",
        f"Status      : {transcript.status}",
        f"Tokens Used : {transcript.total_tokens_used:,} (est. ${transcript.estimated_cost_usd:.6f})",
    ]

    if transcript.migration_plan is not None:
        defect_ids = ", ".join(d.id for d in transcript.migration_plan.defects)
        lines.append(
            f"Architect   : {len(transcript.migration_plan.defects)} primary defects ({defect_ids})"
        )

    if transcript.test_plan:
        lines.append(f"Test-Writer : {len(transcript.test_plan)} contract/regression checks planned")

    if transcript.commit_refs:
        lines.append(f"Commit Refs : {', '.join(transcript.commit_refs)}")

    comp = transcript.static_scan_comparison
    if comp:
        lines.append("")
        lines.append("--- Live Static Security Scan Comparison (AST/regex) ---")
        if "legacy_total" in comp and "modern_total" in comp:
            lines.append(
                f"  SQL string formatting (SEC-01) : {comp['legacy_sqli']} -> {comp['modern_sqli']}"
            )
            lines.append(
                "  Destructive GET routes (SEC-02): "
                f"{comp['legacy_destructive_get']} -> {comp['modern_destructive_get']}"
            )
            lines.append(
                "  Hardcoded credentials          : "
                f"{comp['legacy_hardcoded_cred']} -> {comp['modern_hardcoded_cred']}"
            )
            lines.append(
                f"  Total static findings          : {comp['legacy_total']} -> {comp['modern_total']}"
            )
        elif "legacy_total" in comp:
            lines.append(f"  legacy_flask/ findings         : {comp['legacy_total']}")
        elif "modern_total" in comp:
            lines.append(f"  backend/ findings              : {comp['modern_total']}")

    lines.append("")
    lines.append("--- Refactor <-> PR Reviewer Loop ---")
    for attempt in transcript.attempts:
        verdict = attempt.review_verdict
        verdict_label = "APPROVED" if (verdict and verdict.approved) else "CHANGES REQUESTED"
        mode_note = " [diff-only retry]" if attempt.compressed_retry else ""
        sha_note = f" ({attempt.commit_sha})" if attempt.commit_sha else ""
        lines.append(
            f"  Attempt #{attempt.attempt_number}{sha_note}{mode_note}: "
            f"{verdict_label} | tokens={attempt.prompt_tokens}+{attempt.completion_tokens}"
        )
        lines.append(f"    Refactor: {attempt.summary}")
        if verdict is not None:
            lines.append(f"    Reviewer: {verdict.summary}")
            if verdict.test_result is not None:
                lines.append(
                    f"    Gate    : {verdict.test_result.command} -> "
                    f"exit={verdict.test_result.exit_code} ({verdict.test_result.output_tail})"
                )
            for issue in verdict.blocking_issues:
                lines.append(f"    Blocker : {issue}")
            for comment in verdict.inline_comments:
                lines.append(f"    Inline  : {comment}")

    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, execute the swarm orchestrator, and return exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    replay_mode = bool(args.replay or args.provider is None or args.provider == "replay")
    provider_name = "replay" if replay_mode else str(args.provider)

    provider = create_provider(provider_name, trace_path=args.trace)
    orchestrator = SwarmOrchestrator(
        provider=provider,
        max_retries=args.max_retries,
    )
    transcript = orchestrator.run(
        repo_path=args.repo,
        replay_mode=replay_mode,
        verification_commands=args.verify_cmd or None,
    )

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(transcript.model_dump_json(indent=2), encoding="utf-8")

    print(format_transcript_report(transcript))
    return 0 if transcript.status == "approved" else 1


if __name__ == "__main__":
    raise SystemExit(main())
