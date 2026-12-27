"""What every value in Gold must have (FACTS-005)."""

from datetime import date
from pathlib import Path
from typing import Any


def today() -> date:
    """The day of this run in UTC, which becomes loaded_at. Always called as value_rule.today()."""


def refusal(rows: Path, known: dict[str, set[int]]) -> str:
    """ "refused: ..." for a block that may not be written, else "". known: column of a key to the keys of its list."""


def complete(rows: Path, target: Path, day: date) -> dict[str, Any]:
    """Writes the rows with loaded_at (DATE) as the last column; {"not_matched": 1, "missing": 1, "notes": [...]}."""
