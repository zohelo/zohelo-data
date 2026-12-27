"""The state of every source and step in _control/health.json (OPER-006, OPER-007, OPER-010)."""

from typing import Any

FILE = "_control/health.json"
STATES = "_control/state/"


def health(records: list[dict[str, Any]], states: list[dict[str, Any]], now: str) -> dict[str, Any]:
    """{"made": now, "newest_record": time, "sources": [...]}, one entry per source and step:
    {"source", "step", "state", "since", "last_good", "next_run", "reason"}; "step" is "" for the source as a whole.

    records: as ops/runs/record.py writes them. states: the content of the state files, each with "source", "state",
    "reason" and, when it is about one table, "table". state is "good", "late" or "failed", the worse one counts."""


def read() -> dict[str, Any]:
    """The kept file; empty when there is none."""


def main() -> int:
    """Makes and keeps the file; when the records cannot be read, the old file stays with a warning and it ends 0."""
