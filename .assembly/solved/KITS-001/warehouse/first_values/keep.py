"""The first published values of the main series, table meta.first_published_value (KITS-001). No row is removed."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any
import warnings

import pyarrow as pa
from pyiceberg.exceptions import NoSuchTableError
import yaml

from ingestion.common import r2

TABLE = "meta.first_published_value"
AREA = "PL"
SERIES_FILE = Path(__file__).with_name("series.yaml")
FREQUENCY_NAMES = {"A": "annual", "Q": "quarterly", "M": "monthly"}
SCHEMA = pa.schema(
    [
        ("series", pa.string()),
        ("area", pa.string()),
        ("period", pa.string()),
        ("value", pa.float64()),
        ("seen", pa.string()),
        ("replaced", pa.string()),
        ("raw_sha256", pa.string()),
    ]
)


def series(path: Path | None = None) -> list[dict[str, Any]]:
    """The list of series.yaml: {"source", "code", "reason"} and for some "row"."""
    entries: list[dict[str, Any]] = yaml.safe_load((path or SERIES_FILE).read_text(encoding="utf-8"))
    return entries


def _fact_names(codes: set[str]) -> set[str]:
    """The fact tables that hold a listed measure: fact_<subject area>_<frequency name>."""
    indicators = (
        r2.catalog()
        .load_table("gold.dim_indicator")
        .scan(selected_fields=("measure_key", "subject_area", "frequencies"))
        .to_arrow()
        .to_pylist()
    )
    names: set[str] = set()
    for row in indicators:
        if row["measure_key"] in codes:
            for code in (row["frequencies"] or "").split("|"):
                if code:
                    names.add(f"fact_{row['subject_area']}_{FREQUENCY_NAMES[code]}")
    return names


def _totals(codes: set[str]) -> dict[str, str]:
    """series_key -> measure_key of the total series of the listed measures."""
    lines = (
        r2.catalog()
        .load_table("gold.dim_series")
        .scan(row_filter="is_total = true", selected_fields=("series_key", "measure_key"))
        .to_arrow()
        .to_pylist()
    )
    return {line["series_key"]: line["measure_key"] for line in lines if line["measure_key"] in codes}


def _day(version: str) -> str:
    """The day of a source version: 20261229T080000Z gives 2026-12-29."""
    return f"{version[:4]}-{version[4:6]}-{version[6:8]}"


def _rows_of(name: str, totals: dict[str, str]) -> list[dict[str, Any]]:
    """The values of one fact table for Poland of the total series of a listed measure, as rows to keep."""
    facts = (
        r2.catalog()
        .load_table(f"gold.{name}")
        .scan(
            row_filter=f"geography_key = '{AREA}'",
            selected_fields=("series_key", "period_label", "value", "source_version", "raw_sha256"),
        )
        .to_arrow()
        .to_pylist()
    )
    return [
        {
            "series": totals[fact["series_key"]],
            "area": AREA,
            "period": fact["period_label"],
            "value": float(fact["value"]),
            "seen": _day(fact["source_version"]),
            "replaced": "",
            "raw_sha256": fact["raw_sha256"],
        }
        for fact in facts
        if fact["series_key"] in totals
    ]


def _settled(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows whose series and period stand once; a series with two values for one period gives a warning."""
    count = Counter((row["series"], row["period"]) for row in rows)
    for series_code, period in sorted(key for key, number in count.items() if number > 1):
        warnings.warn(f"{series_code} {period}: two values, neither is kept", stacklevel=2)
    return [row for row in rows if count[(row["series"], row["period"])] == 1]


def now() -> list[dict[str, Any]]:
    """What stands in Gold for the list, as rows with "" in replaced: from the tables gold.fact_<subject>_<frequency>
    (which ones: gold.dim_indicator, as warehouse/kpi.py does), only AREA and only the total of a measure (is_total of
    gold.dim_series). seen is the day of source_version ("20261229T080000Z"), raw_sha256 the original file. When two
    rows stand for one series and period, neither is taken, and one warning names the series."""
    codes = {entry["code"] for entry in series()}
    totals = _totals(codes)
    rows = [row for name in sorted(_fact_names(codes)) for row in _rows_of(name, totals)]
    return _settled(rows)


def _key(row: dict[str, Any]) -> tuple[str, str, str]:
    """The series, area and period under which one value is kept."""
    return row["series"], row["area"], row["period"]


def changes(kept: list[dict[str, Any]], new: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(rows to add, kept rows with the date in "replaced"). The open row of a series, area and period is the one with
    "" in replaced. A new value that differs from it is added, and the open row gets the "seen" of the new one. An equal
    value, and one that was seen before the open row, give nothing."""
    open_rows = {_key(row): row for row in kept if not row["replaced"]}
    added: list[dict[str, Any]] = []
    closed: list[dict[str, Any]] = []
    for row in new:
        before = open_rows.get(_key(row))
        if before is None:
            added.append(row)
        elif before["value"] != row["value"] and row["seen"] > before["seen"]:
            added.append(row)
            closed.append(before | {"replaced": row["seen"]})
            open_rows[_key(row)] = row
    return added, closed


def held() -> list[dict[str, Any]]:
    """All rows of the table; [] while there is no table."""
    try:
        table = r2.catalog().load_table(TABLE)
    except NoSuchTableError:
        return []
    return table.scan().to_arrow().to_pylist()


def write(added: list[dict[str, Any]], closed: list[dict[str, Any]]) -> None:
    """Adds the rows and puts "replaced" into the kept rows that have an end now, in one commit; makes the table when it
    is missing. Writes nothing when both lists are empty."""
    if not added and not closed:
        return
    ends = {(*_key(row), row["seen"]): row for row in closed}
    rows = [ends.get((*_key(row), row["seen"]), row) for row in held()] + added
    catalog = r2.catalog()
    catalog.create_namespace_if_not_exists(TABLE.split(".")[0])
    table = catalog.create_table_if_not_exists(TABLE, schema=SCHEMA)
    table.overwrite(pa.Table.from_pylist(rows, schema=SCHEMA))


def main() -> int:
    """The step gold.first_values, daily: writes changes(held(), now()). Answers 0."""
    added, closed = changes(held(), now())
    write(added, closed)
    return 0
