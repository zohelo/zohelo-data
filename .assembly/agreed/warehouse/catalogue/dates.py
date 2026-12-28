"""Names agreed for warehouse/catalogue/dates.py (CAT-004). They are decided: the limit of values does not count here."""

from __future__ import annotations

from datetime import date


def stated(versions: list[str | None]) -> str:
    """The newest date the publisher states."""


def period(day: date | None, word: str) -> str:
    """The period that begins on this day."""


def checked(sources: list[str], health: list[dict], holds: list[dict]) -> str:
    """The day of the newest check of these sources."""


def table_dates(
    versions: list[str | None],
    day: date | None,
    word: str,
    sources: list[str],
    health: list[dict],
    holds: list[dict],
    changed: int | None,
) -> dict[str, str]:
    """The three dates of a table."""
