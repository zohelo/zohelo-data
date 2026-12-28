"""Texts of Eurostat that are neither a number nor a time, listed when the table is built (CLEAN-004).

The loader builds silver.eurostat_observations one original file at a time. This rule reads the original values of
the files and lists the texts that stand in no value: a time is hours and two digits of minutes up to 59, and it is a
value only with the units TIME_SP or PTP_TIME. ":" and an empty text are no values and are not listed.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import re

import duckdb

TABLE = "silver.eurostat_observations"
TIME_UNITS = ("TIME_SP", "PTP_TIME")
CLOCK = re.compile(r"^\d+:[0-5]\d$")
NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


def _rows(path: Path) -> list[tuple[str, str | None, str | None]]:
    """The dataset, unit and text of every row of one original file."""
    quoted = str(path).replace("'", "''")
    with duckdb.connect() as db:
        return db.execute(f"SELECT dataset_id, unit_code, value_text FROM read_parquet('{quoted}')").fetchall()


def _listed(unit: str | None, text: str | None) -> bool:
    """Whether the text is neither a number nor a time for its unit; no text and ':' are no values."""
    if not text or text == ":":
        return False
    if unit in TIME_UNITS:
        return CLOCK.match(text) is None
    return NUMBER.match(text) is None


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """The texts that are neither a number nor a time, how often, and the dataset; "yes" when there are none."""
    if table != TABLE:
        return "yes"
    listed = [(dataset, text) for path in source for dataset, unit, text in _rows(path) if _listed(unit, text)]
    if not listed:
        return "yes"
    counts = Counter(text for _, text in listed)
    datasets = sorted({dataset for dataset, _ in listed})
    notes = ", ".join(f"{text} ({count})" for text, count in sorted(counts.items()))
    return f"yes: {notes} in {', '.join(datasets)}"
