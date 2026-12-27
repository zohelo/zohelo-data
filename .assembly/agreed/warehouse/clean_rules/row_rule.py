"""One row per key and no empty key in a clean table (CLEAN-001)."""

from pathlib import Path


def key(table: str, root: Path | None = None) -> list[str]:
    """The columns of the test "unique" of the table "silver.x"; empty when it has none."""


def faults(new: Path, columns: list[str]) -> list[str]:
    """ "double: PL, 2024" for each key that is there twice, "empty area: 3 rows" for each column of the key."""


def check_pull_request(root: Path) -> list[str]:
    """The name of every clean table without a test "unique"."""


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes", or "no: " and the faults joined by "; "; "yes" for a table outside silver."""
