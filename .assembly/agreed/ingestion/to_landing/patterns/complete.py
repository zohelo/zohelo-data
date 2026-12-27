"""Is a first load complete (FETCH-012). It uses the state file of progress.py."""

from collections.abc import Iterable


def check(source: str, listed: list[str], stored: Iterable[str], today: str) -> bool:
    """Prints "not complete, 156 names" and keeps the names in "missing" of the state file with "complete": "", or
    prints "complete 2027-01-10, next run "refresh"" and keeps that day; a day that is there already stays."""


def next_run(source: str) -> str:
    """ "refresh" when the state file has a day in "complete" and nothing in "missing", else "first load"."""
