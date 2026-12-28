"""Scenario check of LOAD-015: the table of GUS BDL has a column for the common code.

Written by the architect before the code. ensure_table of ingestion/common/bronze_files.py opens a table for a loader.
What it relies on:

    a column that is only missing at the end of a table is added to it, in one change of the schema and without writing
    data; the property schema.name-mapping.default names it too, because the files of the loaders carry no field ids
    a file without the column can still be added
    the message of any other difference: "silver.x schema differs from the decoder: column 2 is value, not number", the
    first place that differs, with the name in the table and the name in the loader ("nothing" when
    it has no more)
"""

from __future__ import annotations

import importlib
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = [
    "ingestion/common/bronze_files.py",
    "ingestion/to_bronze/gus_bdl/entities.py",
]
OLD = [("entity", "VARCHAR"), ("value", "DOUBLE")]
NEW = [*OLD, ("value_code", "VARCHAR")]
ROWS = [{"entity": "a", "value": 1.5}, {"entity": "b", "value": None}]


def last() -> str:
    """The last column of the loader; the one before it was the last until now."""
    columns = importlib.import_module("ingestion.to_bronze.gus_bdl.entities").SILVER_COLUMNS
    return columns[-1][0] if columns[-2][0] == "value_conflict" else f"{columns[-2:]}"


def opened(store: Store, columns: list[tuple[str, str]]) -> Any:
    """A table with two rows, opened by a loader that knows these columns."""
    import pyarrow as pa

    from ingestion.common import bronze_files as files
    from ingestion.common.r2 import catalog

    if store.exists("silver.proof_values"):
        catalog().drop_table(("silver", "proof_values"))
    made = files.ensure_table(catalog(), ("silver", "proof_values"), OLD, "entity")
    made.append(pa.Table.from_pylist(ROWS, schema=pa.schema([("entity", pa.string()), ("value", pa.float64())])))
    return files.ensure_table(catalog(), ("silver", "proof_values"), columns, "entity")


def added(store: Store) -> str:
    """The table after it was opened with one column more."""
    table = opened(store, NEW)
    names = [field.name for field in table.schema().fields]
    mapped = [name for item in json.loads(table.properties["schema.name-mapping.default"]) for name in item["names"]]
    rows = store.rows("silver.proof_values")
    if names != [name for name, _ in NEW] or mapped != names or len(table.metadata.snapshots) != 1:
        return f"columns {names}, mapped {mapped}, {len(table.metadata.snapshots)} snapshots"
    return f"{len(rows)} rows, value_code {'empty' if {row['value_code'] for row in rows} == {None} else 'filled'}"


def refused(store: Store, columns: list[tuple[str, str]]) -> str:
    """The table opened with columns that differ in another way."""
    try:
        opened(store, columns)
    except RuntimeError as fault:
        stays = list(store.rows("silver.proof_values")[0]) == [name for name, _ in OLD]
        return (
            f"stopped: {str(fault).removeprefix('silver.proof_values schema differs from the decoder: ')}"
            if stays
            else "stopped, but changed"
        )
    return "opened"


def main() -> int:
    """All scenarios of LOAD-015."""
    cases = Cases()
    cases.same("S-LOAD-015-1", "gus_bdl", found=last, expected="value_code")
    with Store() as store:
        cases.same("S-LOAD-015-2", "2 old rows", found=lambda: added(store), expected="2 rows, value_code empty")
        for words, columns, expected in (
            (
                "a column with another name",
                [OLD[0], ("number", "DOUBLE"), NEW[2]],
                "stopped: column 2 is value, not number",
            ),
            ("a new column in the middle", [OLD[0], NEW[2], OLD[1]], "stopped: column 2 is value, not value_code"),
            ("a column fewer", OLD[:1], "stopped: column 2 is value, not nothing"),
        ):
            cases.same("S-LOAD-015-3", words, found=lambda c=columns: refused(store, c), expected=expected)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
