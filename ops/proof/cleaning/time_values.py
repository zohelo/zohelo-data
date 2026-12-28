"""Scenario check of CLEAN-004: times of Eurostat become minutes.

Written by the architect before the code. It builds the part of one file of silver.eurostat_observations with
warehouse/entity.py. What it relies on:

    TIME_SP, PTP_TIME   the two units of Eurostat whose name ends with "(hh:mm)" (code list UNIT, read on
                        27 December 2026). A dataset has values with both, so their rows, also those without a value,
                        get the unit MN (Minute) and keep the unit of before as the last breakdown: "unit" at the end of
                        breakdown_dimensions, TIME_SP or PTP_TIME at the end of breakdown_codes
    a time              hours and two digits of minutes up to 59; hours may have more than two digits
    other rows          stay as they are, value by value
    the list            before_replace of warehouse/clean_rules/time_values.py, agreed in .assembly/agreed/
"""

from __future__ import annotations

import importlib
from pathlib import Path
import tempfile
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ops.proof.cases import Cases

PROVES = ["warehouse/entity/eurostat_observations.sql", "warehouse/clean_rules/time_values.py"]
TABLE = "silver.eurostat_observations"


def made(*cells: tuple[str, str], table: str = TABLE) -> tuple[list[dict[str, Any]], str]:
    """The rows and the answer of the rule for one file with these units and texts."""
    rows = [
        {
            "dataset_id": "tus_20age",
            "freq_code": "A",
            "unit_code": unit,
            "geo_code": "PL",
            "period_key": "2020",
            "value_text": text,
            "status_code": None,
            "series_dimensions": "freq,sex,acl18,unit,geo",
            "series_key": f"A,T,AC{n},{unit},PL",
            "raw_sha256": "a" * 64,
            "source_version": "v1",
        }
        for n, (unit, text) in enumerate(cells)
    ]
    text = pa.string()
    schema = pa.schema([(name, text) for name in rows[0]])
    with tempfile.TemporaryDirectory() as home:
        original, new = Path(home) / "original.parquet", Path(home) / "new.parquet"
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), original)
        importlib.import_module("warehouse.entity").apply("eurostat_observations", str(original), new)
        answer = importlib.import_module("warehouse.clean_rules.time_values").before_replace(table, new, [original])
        return sorted(pq.read_table(new).to_pylist(), key=lambda row: row["breakdown_codes"]), answer


def minutes(text: str, unit: str = "TIME_SP") -> str:
    """The value of one time and its unit in words."""
    (row,), answer = made((unit, text))
    good = (row["unit_code"], row["breakdown_dimensions"], row["breakdown_codes"])
    if good != ("MN", "sex,acl18,unit", f"T,AC0,{unit}") or answer != "yes":
        return f"{good}, {answer}"
    return "no value" if row["value"] is None else f"{row['value']:g} minutes"


def no_time() -> str:
    """The text 1:75 beside good ones."""
    rows, answer = made(("TIME_SP", "1:75"), ("TIME_SP", "1:35"), ("PTP_RT", "99.4"), ("PTP_TIME", ":"))
    values = [row["value"] for row in rows]
    return f'no value; "{answer}"' if values == [None, 95, 99.4, None] else str(values)


def other_texts() -> str:
    """Texts of several kinds."""
    cells = [("PC", "abc"), ("PC", "abc"), ("PC", "1:35"), ("TIME_SP", "12"), ("PC", ""), ("PC", ":"), ("PC", "-1.5")]
    rows, answer = made(*cells)
    return f"{[row['value'] for row in rows]}, {answer}"


def number() -> str:
    """A plain number and everything beside it."""
    (row,), answer = made(("PC", "101.4"))
    same = (row["unit_code"], row["breakdown_dimensions"], row["breakdown_codes"]) == ("PC", "sex,acl18", "T,AC0")
    return f"{row['value']}" if same and answer == "yes" else f"{row}, {answer}"


def main() -> int:
    """All scenarios of CLEAN-004."""
    cases = Cases()
    cases.same("S-CLEAN-004-1", "1:35", found=lambda: minutes("1:35"), expected="95 minutes")
    cases.same("S-CLEAN-004-1", "1:35, PTP_TIME", found=lambda: minutes("1:35", "PTP_TIME"), expected="95 minutes")
    cases.same("S-CLEAN-004-1", "11:36", found=lambda: minutes("11:36"), expected="696 minutes")
    cases.same("S-CLEAN-004-1", "100:00", found=lambda: minutes("100:00"), expected="6000 minutes")
    cases.same("S-CLEAN-004-1", "no value in a unit of time", found=lambda: minutes(":"), expected="no value")
    cases.same("S-CLEAN-004-2", "0:07", found=lambda: minutes("0:07"), expected="7 minutes")
    cases.same("S-CLEAN-004-2", "0:00", found=lambda: minutes("0:00"), expected="0 minutes")
    cases.same("S-CLEAN-004-3", "1:75, once", found=no_time, expected='no value; "yes: 1:75 (1) in tus_20age"')
    cases.same(
        "S-CLEAN-004-3",
        "several texts",
        found=other_texts,
        expected="[None, None, None, None, None, None, -1.5], yes: 12 (1), 1:35 (1), abc (2) in tus_20age",
    )
    cases.same(
        "S-CLEAN-004-3",
        "another table",
        found=lambda: made(("PC", "abc"), table="silver.dbw_observations")[1],
        expected="yes",
    )
    cases.same("S-CLEAN-004-4", "101.4", found=number, expected="101.4")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
