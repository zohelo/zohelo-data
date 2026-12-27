"""The state of every source and step in _control/health.json (OPER-006, OPER-007, OPER-010).

The same run keeps _control/runs.json, one line per run and source of the last 12 weeks: the portal cannot open the
thousands of single records for its grid of weeks (PORT-004) and the last runs of a source (PORT-005)."""

from typing import Any

FILE = "_control/health.json"
STATES = "_control/state/"
RUNS = "_control/runs.json"


def health(
    records: list[dict[str, Any]],
    states: list[dict[str, Any]],
    now: str,
    before: dict[str, Any] | None = None,
    next_runs: dict[str, str] | None = None,
    full: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """{"made": now, "newest_record": time, "sources": [...]}, one entry per source and step:
    {"source", "step", "state", "since", "last_good", "last_failed", "next_run", "reason", "run"}; "step" is "" for the
    source as a whole. Times are "2026-12-24T12:58Z", "" when there is none; more fields may be added.

    records: as ops/runs/record.py writes them. states: what the state files say, each with "source", "state",
    "reason" and, when it is about one table, "table". state is one of these, and the first of them counts:
    "ended" (SRC-003), "on hold" (FETCH-006), "waiting" (a file or a permission that only the owner can give; the reason
    says what to do), "failed", "late", "good". From OPER-010 on the file also has "quiet" (ops/runs/quiet_days.py).
    before: the kept file; what the records do not name stays as it was. next_runs: source to its next run.
    full: source to the steps of its full run; without it all its steps that are known.

    A run ended at the "end" of its record. "since" is when the present state began, "run" the newest run. "stopped by
    the system" is failed; "stopped by a person" is no result and changes nothing. Of several jobs of one step in one
    run the worst counts. A source that failed is good again only when one later run holds every step of `full`, all
    good (OPER-007); a source that never failed is good."""


def runs(
    records: list[dict[str, Any]],
    now: str,
    before: dict[str, Any] | None = None,
    missed: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """{"made": now, "runs": [...]}, the newest first, one entry per run and source of the last 84 days:
    {"run": "77", "source": "nbp", "start", "end", "result", "reason"}; start is the first and end the last of its
    steps, result and reason are those of its worst step ("good" only when all are). before: the kept file; its entries
    stay, and new records of a run that it knows are added to them.

    missed: planned times without a start, {"source", "at"}: no run of the source began within 24 hours after its time.
    Each is an entry with "run": "", "result": "not started" and its time as start and end."""


def by_person(run: str) -> bool:
    """Did a person stop this run? GitHub is asked: a job that ended "cancelled" has the annotation
    "The run was canceled by @<name>." (/check-runs/<job>/annotations). A limit of time, or a newer run that took its
    place, leaves other words. Kept for the length of the program (OPER-007)."""


def read() -> dict[str, Any]:
    """The kept file; empty when there is none."""


def main(now: str = "") -> int:
    """Makes and keeps the file; when the records cannot be read, the old file stays with a warning and it ends 0.

    Only the records since the day before the newest one of the kept file are read. Of the files below STATES counts
    every object with a "reason": the file itself, an entry of its list or one of its values. Without "source" it
    belongs to "platform", without "state" it is "late", without "table" its name in the file is the table. A file of
    state/holds/ puts each of its "sources" on hold, reason "publisher on hold" (ops/runs/due.py)."""
