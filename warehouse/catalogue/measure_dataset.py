"""Checks that every measure of gold.dim_measure leads to a row of gold.dim_dataset (CAT-019).

The step is started after gold.publish. It prints the measures whose dataset_key has no row in dim_dataset,
and it answers 1 when there are any, so that the last good list stays.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from ingestion.common import r2
from warehouse.catalogue import links

ROOT = Path(__file__).resolve().parents[2]
DATASET_FILE = "warehouse/models/gold/dim_dataset.sql"
MEASURE_FILE = "warehouse/models/gold/poc_dim_measure.sql"


def _tables(root: Path) -> tuple[str, str]:
    """The names of the table of dim_dataset and the table of dim_measure, wherever they stand."""
    places = links.models(root)
    return places[DATASET_FILE], places[MEASURE_FILE]


def _keys(name: str) -> list[Any]:
    """The dataset_key of every row of the table name."""
    rows = r2.catalog().load_table(name).scan(selected_fields=("dataset_key",)).to_arrow().to_pylist()
    return [row["dataset_key"] for row in rows]


def _missing(measures: list[Any], datasets: set[Any]) -> list[Any]:
    """The dataset_key of each measure that has no row in the datasets, once per measure."""
    return [key for key in measures if key not in datasets]


def main() -> int:
    """Prints the measures without a dataset; answers 1 when there are any, else 0."""
    argparse.ArgumentParser(description="Checks that every measure leads to its dataset.").parse_args()
    dataset_table, measure_table = _tables(ROOT)
    missing = _missing(_keys(measure_table), set(_keys(dataset_table)))
    if not missing:
        print("measures without a dataset: 0")
        return 0
    count = len(missing)
    word = "measure" if count == 1 else "measures"
    print(f"::error::{count} {word} without a dataset: {', '.join(sorted(set(missing)))}")
    return 1
