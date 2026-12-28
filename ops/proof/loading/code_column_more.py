"""Scenario check of LOAD-016: the tables of GUS DBW and Eurostat have a column for the common code.

Written by the architect before the code. The loaders open their tables with ensure_table, which adds a column that is
new at the end (LOAD-015).
"""

from __future__ import annotations

import importlib

from ops.proof.cases import Cases

PROVES = ["ingestion/to_bronze/gus_dbw/entities.py", "ingestion/to_bronze/eurostat/entities.py"]


def last(source: str) -> str:
    """The last column of a loader; the one before it was the last until now."""
    columns = importlib.import_module(f"ingestion.to_bronze.{source}.entities").SILVER_COLUMNS
    if columns[-2][0] != "source_version" or columns[-1][1] != "VARCHAR":
        return f"{columns[-2:]}"
    return str(columns[-1][0])


def main() -> int:
    """The scenario of LOAD-016."""
    cases = Cases()
    cases.same(
        "S-LOAD-016-1",
        "gus_dbw, eurostat",
        found=lambda: f"{last('gus_dbw')}, {last('eurostat')}",
        expected="value_code, value_code",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
