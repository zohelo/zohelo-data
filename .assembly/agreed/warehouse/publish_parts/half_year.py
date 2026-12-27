"""Half-years in the third form (PUBL-009)."""

from datetime import date


def period(day: date) -> str:
    """The name of the half-year of this day: 2026-01-01 -> "2026-S1", 2026-07-01 -> "2026-S2". Its frequency is "S"."""
