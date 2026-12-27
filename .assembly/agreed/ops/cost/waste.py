"""What was read more than once in a month (STORE-005), from the file of the month of catalog_budget.py."""

from typing import Any


def report(month: dict[str, Any]) -> list[str]:
    """First "nbp: receipts: reads 300" for each source that read receipts one by one (all its steps together), then
    "silver.x: 2 reads, bronze.verify" for each table and step; the most first, equal numbers by name."""


def main() -> None:
    """Prints the report of the present month (UTC) as one notice "read more than once" with {"lines": [...]}, by
    ingestion.common.report.annotate; nothing when there is no line or no file."""
