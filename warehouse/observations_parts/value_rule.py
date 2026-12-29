"""What every value in Gold must have (FACTS-005)."""

from __future__ import annotations

from pathlib import Path

import duckdb

REQUIRED = (
    ("source_system", "a source"),
    ("unit_key", "a unit"),
    ("date_key", "a period"),
    ("geography_key", "an area"),
)


def _empty(column: str) -> str:
    """The condition that a column is empty or an empty text."""
    return f"{column} is null or cast({column} as varchar) = ''"


def _empty_faults(path: str) -> list[str]:
    """The values without a source, unit, period or area, as the words of the refusal."""
    con = duckdb.connect()
    try:
        counts = con.execute(
            "select "
            + ", ".join(f"count(*) filter (where {_empty(column)})" for column, _ in REQUIRED)
            + f" from read_parquet('{path}')"
        ).fetchone()
    finally:
        con.close()
    return [
        f"{count} value{'s' if count != 1 else ''} without {words}"
        for (_, words), count in zip(REQUIRED, counts, strict=True)
        if count
    ]


def _doubles(path: str) -> list[str]:
    """The first series with its period twice, and how many more there are."""
    con = duckdb.connect()
    try:
        groups = con.execute(
            f"select series_key, min(period_label) from read_parquet('{path}') "
            "group by series_key, date_key having count(*) > 1 order by series_key, date_key"
        ).fetchall()
    finally:
        con.close()
    if not groups:
        return []
    text = f"double {groups[0][0]} {groups[0][1]}"
    if len(groups) > 1:
        text += f" and {len(groups) - 1} more"
    return [text]


def refusal(rows: Path, known: dict[str, set[int]]) -> str:
    """ "refused: ..." for a block that may not be written, else "". known: column of a key to the keys of its list."""
    path = str(rows).replace("'", "''")
    faults = _empty_faults(path) + _doubles(path)
    return f"refused: {'; '.join(faults)}" if faults else ""
