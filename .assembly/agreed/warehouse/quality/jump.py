"""The published values, and marks at sudden jumps (QUAL-005)."""

from typing import Any

FOLDER = "06_published/v2/kpi/"  # <kpi>/series.json in the lakehouse bucket
FILE = "_control/kpi_marks.json"  # a list of the entries of marks()


def published() -> dict[str, dict[str, float]]:
    """Every published series: its name to {period: value}, for example
    "unemployment_rate|eurostat|PL|" and "population|gus_bdl|PL|age=Y0,sex=F" (the members by name). Empty values are
    left out, and a series of another frequency has its own periods."""


def marks(old: dict[str, dict[str, float]], new: dict[str, dict[str, float]], kept: list[dict[str, Any]]) -> list[Any]:
    """{"series", "period", "value", "before", "mark", "confirmed"} of every value to look at. mark is "check"; it is ""
    once "confirmed" holds the day on which the owner agreed."""
