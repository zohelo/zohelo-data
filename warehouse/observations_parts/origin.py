"""From a value in Gold to the original file (FACTS-009). Used by the marks of sudden jumps (QUAL-005)."""

from __future__ import annotations

import argparse
import csv
from datetime import date, datetime
from pathlib import Path
import re
from typing import Any

from pyiceberg.expressions import And, EqualTo

from ingestion.common.r2 import catalog, landing_objects, req, s3

KPI_DIR = Path(__file__).resolve().parents[2] / "warehouse" / "seed_rows" / "kpi_measure"
FIELDS = ("series_key", "measure_key", "source_system", "raw_sha256")
NEEDED = {"series_key", "raw_sha256", "geography_key", "frequency", "date_key"}


def origin(series: str, area: str, period: str) -> dict[str, str]:
    """{"file", "address", "time", "sha256"} for a value: series is a KPI ("unemployment_rate") or a measure_key, area a
    geography_key ("PL"), period as in the published files ("2026-11", "2026-Q3", "2026"). An unknown value raises
    LookupError."""
    row = value_row(series, area, period)
    source, sha = row["source_system"], row["raw_sha256"]
    receipt = landing_objects(s3(), req("STORAGE_LANDING_BUCKET_NAME"), source)[sha]
    address = archived(source, sha) or receipt["key"]
    return {"file": receipt["entity"], "address": address, "time": iso(receipt["key"]), "sha256": sha}


def kpi_rows() -> list[dict[str, str]]:
    """Every row of the lists of KPI measures."""
    rows: list[dict[str, str]] = []
    for path in sorted(KPI_DIR.glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            rows.extend(csv.DictReader(handle))
    return rows


def patterns(series: str) -> list[str]:
    """The measure patterns of a KPI, the lowest priority first; the series itself when it is no KPI."""
    ranked = sorted((row for row in kpi_rows() if row["kpi_key"] == series), key=lambda row: int(row["priority"]))
    return [row["measure_key_pattern"] for row in ranked] or [series]


def like(pattern: str) -> re.Pattern[str]:
    """The SQL "like" pattern as a regular expression."""
    parts = {"%": ".*", "_": "."}
    return re.compile("".join(parts.get(char, re.escape(char)) for char in pattern))


def period_key(period: str) -> tuple[str, date]:
    """The frequency and the first day of a period as in the published files."""
    year, _, rest = period.partition("-")
    if not rest:
        return "A", date(int(year), 1, 1)
    if rest[0] == "S":
        return "S", date(int(year), 1 + 6 * (int(rest[1]) - 1), 1)
    if rest[0] == "Q":
        return "Q", date(int(year), 1 + 3 * (int(rest[1]) - 1), 1)
    month, _, day = rest.partition("-")
    if day:
        return "D", date(int(year), int(month), int(day))
    return "M", date(int(year), int(month), 1)


def value_tables(cat: Any) -> list[Any]:
    """The tables of values in gold: fact tables and the observations of a source, that hold a series and a file."""
    tables: list[Any] = []
    for identifier in cat.list_tables("gold"):
        name = identifier[-1]
        if not (name.startswith("fact_") or name.endswith("_observations")):
            continue
        table = cat.load_table(f"gold.{name}")
        if {field.name for field in table.schema().fields} >= NEEDED:
            tables.append(table)
    return tables


def scan(table: Any, area: str, frequency: str, day: date) -> list[dict[str, Any]]:
    """The rows of one table for this area, frequency and first day."""
    condition = And(EqualTo("geography_key", area), EqualTo("frequency", frequency), EqualTo("date_key", day))
    return table.scan(row_filter=condition, selected_fields=FIELDS).to_arrow().to_pylist()


def value_row(series: str, area: str, period: str) -> dict[str, Any]:
    """The first row of Gold for this series, area and period, by the priority of the measures."""
    frequency, day = period_key(period)
    cat = catalog()
    for pattern in patterns(series):
        matcher = like(pattern)
        for table in value_tables(cat):
            for row in scan(table, area, frequency, day):
                if matcher.fullmatch(row["measure_key"]) or matcher.fullmatch(row["series_key"]):
                    return row
    raise LookupError(f"no value: {series} {area} {period}")


def archived(source: str, sha: str) -> str | None:
    """The address of the copy of the file in the Archive, when it is there."""
    listing = s3().list_objects_v2(Bucket=req("STORAGE_LANDING_BUCKET_NAME"), Prefix=f"05_archive/{source}/raw/{sha}.")
    found = listing.get("Contents", [])
    return found[0]["Key"] if found else None


def iso(key: str) -> str:
    """The time a file was downloaded, read from its name (...20261223__20261223T060000Z.zip), as
    2026-12-23T06:00:00Z."""
    stamp = key.rsplit("__", 1)[1].split(".")[0]
    return datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv: list[str] | None = None) -> int:
    """Prints the address, the day and the SHA-256 of the file of one value."""
    parser = argparse.ArgumentParser(description="The original file of a value in Gold.")
    parser.add_argument("series")
    parser.add_argument("area")
    parser.add_argument("period")
    args = parser.parse_args(argv)
    try:
        found = origin(args.series, args.area, args.period)
    except LookupError as fault:
        print(fault)
        return 1
    print(f"{found['address']}, {found['time'][:10]}, {found['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
