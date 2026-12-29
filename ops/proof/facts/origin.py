"""Scenario check of FACTS-009: from a value in Gold to the original file.

Written by the architect before the code. warehouse/observations_parts/origin.py has the agreed function
origin(series, area, period) (.assembly/agreed/warehouse/observations_parts/origin.py) and is started by hand:

    python -m warehouse.observations_parts.origin unemployment_rate PL 2026-11
        05_archive/gus_dbw/raw/9f2c...bin, 2026-12-23, 9f2c...                address, day of download, SHA-256
    python -m warehouse.observations_parts.origin --sample 100 --seed 1
        100 values, 100 files                                                 values, and how many have their file
        original file missing: <SHA-256>                                      one line for each file that is gone

The value: series is a KPI, a measure_key or a series_key. A KPI means its measures in warehouse/seed_rows/kpi_measure/
*.csv (measure_key_pattern as in SQL "like"), the lowest priority first; the first one that has a value for the area and
the period counts. The value is looked up in all tables of values (gold.fact_*_<frequency> and
gold.<source>_observations; a table without the columns series_key and raw_sha256 is none). The period 2026, 2026-S2,
2026-Q3, 2026-11 or 2026-11-05 is the date_key of its first day and the frequency that goes with its form.

The file: the row names its source (source_system) and the SHA-256 of the file (raw_sha256). The receipts in
01_landing/ say which file that is (ingestion/common/r2.py landing_objects); the copy in the Archive
(05_archive/<source>/raw/<SHA-256>.bin or .zst, r2.archived) is the address, and the file in 01_landing/ when it is not
archived yet. When several rows fit, the file downloaded last is named. In the answer of origin() "file" is the entity
of the receipt and "time" its ingested_at as 2026-12-23T06:00:00Z.

A file that is in neither place: address "original file missing", time and file from the receipt, or "" without one; the
program prints "original file missing: <SHA-256>". It ends with 1 then, and also, after "no value: <the three words>",
for a value that Gold does not have. Nothing is written anywhere.

--sample chooses by chance from all tables of values; the same seed chooses the same values (the default is 1). When
Gold has fewer values it takes all.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.product import Product
from ops.proof.store import BUCKETS, Store
from ops.proof.worlds.facts_origin import COLUMNS, KPIS, MEASURES, NOVEMBER, ask, digest, function, put, row, short

PROVES = ["warehouse/observations_parts/origin.py"]


def one_value(cases: Cases, store: Store) -> None:
    """Questions about single values."""
    rate, other = "gus_dbw:9_1_1_2:5", "gus_bdl:P9:x"
    november = [
        row(NOVEMBER, rate, "2026-11-01"),
        row(2, rate, "2026-10-01"),
        row(3, rate, "2026-11-01", area="TERC:02"),
        row(4, "gus_dbw:9_1_1_2:6", "2026-11-01"),
        row(5, other, "2026-10-01"),
    ]
    fill(store, "gold.fact_labour_market_monthly", COLUMNS, november)
    fill(store, "gold.fact_labour_market_annual", COLUMNS, [row(6, rate, "2026-01-01", "A")])
    fill(store, "gold.gus_bdl_observations", COLUMNS, [row(7, "gus_bdl:P8:y", "2026-07-01", "Q")])
    halves = [row(8, rate, "2026-01-01", "S"), row(9, rate, "2026-07-01", "S")]
    fill(store, "gold.fact_labour_market_semiannual", COLUMNS, halves)
    fill(store, "gold.fact_monument", "monument_id", [{"monument_id": "1"}])  # a fact without periods
    first = put(store, NOVEMBER)
    put(store, 2)
    put(store, 3)
    put(store, 5, source="gus_bdl")
    put(store, 6, day="20260301")
    put(store, 8)
    put(store, 9)
    waiting = put(store, 7, source="gus_bdl", place="landing", day="20261224")
    put(store, 4, place="gone")

    cases.same(
        "S-FACTS-009-1",
        "unemployment_rate, PL, 2026-11",
        found=lambda: short(ask(store, "unemployment_rate", "PL", "2026-11")),
        expected="05_archive/gus_dbw/... , 2026-12-23, 9f2c...",
    )
    cases.same(
        "S-FACTS-009-1",
        "the same answer in full",
        found=lambda: ask(store, "unemployment_rate", "PL", "2026-11"),
        expected=f"{first}, 2026-12-23, {digest(NOVEMBER)}",
    )
    cases.same(
        "S-FACTS-009-1",
        "the agreed function",
        found=lambda: function(store, rate, "PL", "2026-11"),
        expected={
            "file": f"file_{NOVEMBER}",
            "address": first,
            "time": "2026-12-23T06:00:00Z",
            "sha256": digest(NOVEMBER),
        },
    )
    cases.same(
        "S-FACTS-009-1",
        "October comes from the measure with the lowest priority",
        found=lambda: function(store, "unemployment_rate", "PL", "2026-10")["sha256"],
        expected=digest(5),
    )
    cases.same(
        "S-FACTS-009-1",
        "the year is another value than January",
        found=lambda: (
            function(store, "unemployment_rate", "PL", "2026")["sha256"],
            function(store, "unemployment_rate", "PL", "2026-01"),
        ),
        expected=(digest(6), "LookupError"),
    )
    cases.same(
        "S-FACTS-009-1",
        "the two halves of a year",
        found=lambda: [function(store, rate, "PL", half)["sha256"] for half in ("2026-S1", "2026-S2")],
        expected=[digest(8), digest(9)],
    )
    cases.same(
        "S-FACTS-009-1",
        "a quarter in the table of the other values, by its series, not archived yet",
        found=lambda: ask(store, "gus_bdl:P8:y|PL|{}", "PL", "2026-Q3"),
        expected=f"{waiting}, 2026-12-24, {digest(7)}",
    )
    cases.same(
        "S-FACTS-009-3",
        "a value that Gold does not have",
        found=lambda: ask(store, "unemployment_rate", "PL", "1999-01", fails=True),
        expected="no value: unemployment_rate PL 1999-01",
    )


def many_values(cases: Cases, store: Store) -> None:
    """Values chosen by chance out of 120, which came from 40 files."""
    for name in ("gold.fact_labour_market_annual", "gold.gus_bdl_observations"):
        fill(store, name, COLUMNS, [])
    months = [f"{year}-{month:02}-01" for year in (2024, 2025, 2026) for month in range(1, 11)]
    values = [row(100 + n % 40, f"gus_dbw:9_{n // 30}:5", months[n % 30]) for n in range(120)]
    fill(store, "gold.fact_labour_market_monthly", COLUMNS, values)
    for number in range(100, 140):
        put(store, number)
    store.files.delete_object(Bucket=BUCKETS[0], Key=f"05_archive/gus_dbw/raw/{digest(105)}.bin")


def main() -> int:
    """All scenarios of FACTS-009."""
    cases = Cases()
    with Store() as store, Product() as product:
        product.add(KPIS, MEASURES)
        one_value(cases, store)
        many_values(cases, store)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
