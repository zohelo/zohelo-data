"""The state of every source and step in _control/health.json (OPER-006, OPER-007, OPER-010).

The same run keeps _control/runs.json, one line per run and source of the last 12 weeks: the portal cannot open the
thousands of single records for its grid of weeks (PORT-004) and the last runs of a source (PORT-005)."""

from typing import Any

FILE = "_control/health.json"
STATES = "_control/state/"
RUNS = "_control/runs.json"


def health(records: list[dict[str, Any]], states: list[dict[str, Any]], now: str) -> dict[str, Any]:
    """{"made": now, "newest_record": time, "sources": [...]}, one entry per source and step:
    {"source", "step", "state", "since", "last_good", "next_run", "reason"}; "step" is "" for the source as a whole.

    records: as ops/runs/record.py writes them. states: the content of the state files, each with "source", "state",
    "reason" and, when it is about one table, "table". state is "good", "late" or "failed", the worse one counts.
    A state file may also say "on hold" (FETCH-006), "waiting" (a file or a permission that only the owner can give; the
    reason says what to do) or "ended" (SRC-003). From OPER-010 on the answer also has "quiet": {"days", "goal",
    "last_break"}."""


def runs(records: list[dict[str, Any]], now: str) -> dict[str, Any]:
    """{"made": now, "runs": [...]}, the newest first, one entry per run and source of the last 84 days:
    {"run": "77", "source": "nbp", "start", "end", "result", "reason"}; start is the first and end the last of its
    steps, result and reason are those of its worst step ("good" only when all are). A planned run that did not start
    is an entry with "run": "", "result": "not started" and its time as start and end."""


def read() -> dict[str, Any]:
    """The kept file; empty when there is none."""


def main() -> int:
    """Makes and keeps the file; when the records cannot be read, the old file stays with a warning and it ends 0."""
