"""The first published values of the main series, table meta.first_published_value (KITS-001). No row is removed."""

from pathlib import Path
from typing import Any

TABLE = "meta.first_published_value"
COLUMNS = ("series", "area", "period", "value", "seen", "replaced", "raw_sha256")


def series(path: Path | None = None) -> list[dict[str, str]]:
    """The list of series.yaml: {"source", "code", "reason"}."""


def changes(kept: list[dict[str, Any]], new: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(rows to add, kept rows that get the date in "replaced"). Rows have the names of COLUMNS; seen and replaced are
    "YYYY-MM-DD" or ""; new rows have "" in replaced. A new value equal to the open one of its series, area and period
    gives nothing."""


def keep(new: list[dict[str, Any]]) -> int:
    """Writes the changes to the table and answers the number of added rows."""


def main() -> int:
    """The step gold.first_values."""
