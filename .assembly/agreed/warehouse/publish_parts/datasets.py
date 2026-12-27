"""Datasets for other people (PUBL-014): the list warehouse/published/datasets.yaml, one table file for each."""

from pathlib import Path
from typing import Any

FILE = Path(__file__).resolve().parents[1] / "published" / "datasets.yaml"  # main() reads it
COLUMNS = ("kpi", "source", "dataset", "area", "period", "members", "value", "unit", "status", "commercial")


def table(rows: list[dict[str, Any]]) -> bytes:
    """The Parquet file: COLUMNS in this order; value a decimal number of double precision, commercial true or false,
    all others text. Sorted by all columns from the first to the sixth."""


def main() -> int:
    """The step publish.datasets."""
