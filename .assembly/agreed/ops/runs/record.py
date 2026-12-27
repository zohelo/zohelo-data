"""One small file per run (OPER-004)."""

from typing import Any

FOLDER = "_control/runs"


def record(
    *,
    run: str,
    source: str,
    step: str,
    start: str,
    end: str,
    status: str,
    error: str = "",
    files: int = 0,
    rows: int = 0,
    requests: int = 0,
    version: str = "",
    job: int | None = None,
) -> dict[str, Any]:
    """The record: the same names and "result", "reason" instead of status and error. status is the one of the job in
    GitHub: "success" is "good", "failure" is "failed", "cancelled" is "stopped by the system"; "cancelled by a person"
    is "stopped by a person", which no job can know of itself (ops/runs/health.py, by_person). The reason is the first
    line of the error without its kind, at most 300 characters. start and end are times such as
    "2026-12-27T12:58:00Z"."""


def address(record: dict[str, Any]) -> str:
    """For example "_control/runs/<day of the start>/<run>-<step>.json", with "-<job>" before ".json" for a numbered
    job."""


def write(record: dict[str, Any]) -> bool:
    """Keeps the record; tries 4 times with time.sleep between, then warns "record not written" and answers False."""


def records(since: str) -> list[dict[str, Any]]:
    """All records from that date ("YYYY-MM-DD") on, the oldest first."""
