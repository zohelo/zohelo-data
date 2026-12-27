"""The terms of every source, as one list (ACCESS-005): warehouse/seed_rows/licence and ops/access/credit_terms.csv."""

from pathlib import Path
from typing import Any


def terms(root: Path | None = None) -> dict[str, dict[str, Any]]:
    """Key of terms ("cc_by_4_0_gus") to all columns of both lists, with "credit_pl", "credit_en" and
    "changes_must_be_stated" (True or False)."""


def of_source(source: str, root: Path | None = None) -> dict[str, Any] | None:
    """The terms of an approved source with its "key" added, or None when they are not settled."""


def check_pull_request(root: Path) -> list[str]:
    """One text per fault: "<key>: <missing column>" and "<register file>: write it in the list of terms"."""
