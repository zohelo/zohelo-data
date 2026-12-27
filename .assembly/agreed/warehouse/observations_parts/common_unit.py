"""The value in the common unit, beside the published one (FACTS-006)."""

from pathlib import Path

COLUMN = "common_value"  # DOUBLE, the last column of every table of values


def factors(root: Path | None = None) -> dict[tuple[str, str], float]:
    """Source and unit code as published, to the number to multiply by; only units that have a common unit."""


def add(rows: Path, target: Path, root: Path | None = None) -> None:
    """Writes the rows with common_value as the last column."""


def expression(fact: str, unit: str, has_column: bool = True) -> str:
    """SQL for a reader that has joined gold.dim_unit as `unit` on unit_sk: the written common value, else the value
    times common_factor (DIM-005). has_column=False for a table that was not written again and has no column yet."""
