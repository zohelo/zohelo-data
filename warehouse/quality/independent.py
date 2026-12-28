"""Data quality: one failure does not stop the others (QUAL-002, part 1: the outcome of a build)."""

from __future__ import annotations


def outcome(result: dict[str, str]) -> str:
    """What the build did: the tables built and the tables kept as they were, each in alphabetical order."""
    built = sorted(table for table, state in result.items() if state == "built")
    kept = sorted(table for table, state in result.items() if state != "built")
    built_text = ", ".join(built) or "nothing"
    kept_text = ", ".join(kept) or "nothing"
    return f"built: {built_text}; kept: {kept_text}"


def ended(result: dict[str, str]) -> None:
    """Prints how the build ended, as outcome() tells it."""
    print(outcome(result))
