#!/usr/bin/env python3
"""Dev trial of Gold redesign P2 PR 4 (#3644): gold.dim_indicator and gold.indicator_additivity.

Read-only against production. Compiles the two models and their singular tests with `dbt compile --target prod`
(dbt connects to the R2 Data Catalog to resolve relations; nothing is built) and runs the compiled SELECTs through
ops.gold_keys.connect() (R2 attached READ_ONLY as `r2`) into in-memory temp tables. Nothing is written to R2.

gold.indicator_additivity does not exist in production yet: its compiled SELECT reads the CSV files of this checkout
(warehouse/seed_rows/indicator_additivity/*.csv) into a temp table, and every compiled reference to
r2.gold.indicator_additivity (and to r2.gold.dim_indicator in the tests) is replaced by the temp table.

Reports:
  - rows of dim_indicator against the activated rows of production gold.dim_measure + 2;
  - indicator_sk and measure_key: rows, not null, distinct;
  - additivity by value and basis; frequency '_U' (several frequencies) count;
  - per source: measures, unknown, unknown share (top 20 by unknown measures);
  - the four singular tests (rows, sum KPI without non_additive, unknown share (warn), pattern ties) on the result;
  - source_sk / unit_sk: the natural keys missing from production dim_source / dim_unit (none expected; '_U' is
    added by PR 3 and may be missing from production until it is built);
  - accepted values of additivity and additivity_basis, and nulls in frequency, source_sk, unit_sk.

Run when no build is in flight:
    PYTHONPATH=. python dev/p2_indicator_trial.py [--no-compile]
Exit 1 when an error-severity check fails. Delete dev/ before the merge.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = ROOT / "warehouse"
sys.path.insert(0, str(ROOT))

COMPILED = WAREHOUSE / "target" / "compiled" / "zohelo"
MODELS = {
    "indicator_additivity": COMPILED / "models" / "gold" / "seed_rows" / "indicator_additivity.sql",
    "poc_dim_indicator": COMPILED / "models" / "gold" / "poc_dim_indicator.sql",
}
TESTS = {  # test → severity
    "dim_indicator_rows": "error",
    "dim_indicator_sum_kpi_additivity": "error",
    "dim_indicator_unknown_share": "warn",
    "indicator_additivity_pattern_ties": "error",
}
ADDITIVITY = ("additive", "semi_additive_time", "non_additive", "unknown")
BASIS = ("declared", "unit_rate", "none")


def relation(table: str) -> re.Pattern[str]:
    """A compiled reference to r2.gold.<table>, quoted or not."""
    return re.compile(rf'"?r2"?\s*\.\s*"?gold"?\s*\.\s*"?{table}"?(?![a-z0-9_])')


def compile_nodes() -> None:
    command = [
        "dbt", "compile", "--target", "prod", "--project-dir", str(WAREHOUSE), "--profiles-dir", str(WAREHOUSE),
        "--select", *MODELS, *TESTS,
    ]  # fmt: skip
    subprocess.run(command, cwd=WAREHOUSE, check=True)


def local(sql: str) -> str:
    """The compiled SQL with the new tables read from the temp tables of this trial."""
    sql = relation("indicator_additivity").sub("new_indicator_additivity", sql)
    return relation("dim_indicator").sub("new_dim_indicator", sql)


def scalar(con, sql: str):
    return con.sql(sql).fetchall()[0]


def show(con, sql: str, title: str) -> list[tuple]:
    print(f"\n-- {title}")
    result = con.sql(sql)
    rows = result.fetchall()
    print(" | ".join(result.columns))
    for row in rows:
        print(" | ".join("" if v is None else str(v) for v in row))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-compile", action="store_true", help="use the SQL compiled by an earlier run")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    if not args.no_compile:
        compile_nodes()
    from ops import gold_keys

    con = gold_keys.connect()
    failures: list[str] = []
    warnings: list[str] = []

    additivity_sql = MODELS["indicator_additivity"].read_text(encoding="utf-8")
    con.execute(f"create or replace temp table new_indicator_additivity as {additivity_sql}")
    indicator_sql = local(MODELS["poc_dim_indicator"].read_text(encoding="utf-8"))
    if relation("indicator_additivity").search(indicator_sql):
        failures.append("poc_dim_indicator: a reference to r2.gold.indicator_additivity was not replaced")
    con.execute(f"create or replace temp table new_dim_indicator as {indicator_sql}")

    declared = scalar(con, "select count(*), count(distinct source_system) from new_indicator_additivity")
    print(f"indicator_additivity (local CSV files): {declared[0]} rows, {declared[1]} sources")

    rows, activated, measures = scalar(
        con,
        "select (select count(*) from new_dim_indicator), "
        "(select count(*) from r2.gold.dim_measure where activated), (select count(*) from r2.gold.dim_measure)",
    )
    print(f"dim_indicator rows {rows}; production dim_measure {measures} rows, {activated} activated (+2 = {activated + 2})")
    if rows != activated + 2:
        failures.append(f"dim_indicator: {rows} rows, expected {activated + 2}")

    for column in ("indicator_sk", "measure_key"):
        total, filled, distinct = scalar(
            con, f"select count(*), count({column}), count(distinct {column}) from new_dim_indicator"
        )
        print(f"{column}: rows {total}, not null {filled}, distinct {distinct}")
        if not total == filled == distinct:
            failures.append(f"dim_indicator: {column} null or not unique")

    nulls = scalar(
        con,
        "select count(*) filter (where frequency is null), count(*) filter (where source_sk is null), "
        "count(*) filter (where unit_sk is null), count(*) filter (where additivity is null), "
        "count(*) filter (where additivity_basis is null), count(*) filter (where unit_key is null and not is_special) "
        "from new_dim_indicator",
    )
    print(
        f"nulls: frequency {nulls[0]}, source_sk {nulls[1]}, unit_sk {nulls[2]}, additivity {nulls[3]}, "
        f"additivity_basis {nulls[4]}; measures without a unit code (unit_sk of '_U') {nulls[5]}"
    )
    if any(nulls[:5]):
        failures.append("dim_indicator: nulls in a not_null column")
    bad = scalar(
        con,
        f"select count(*) filter (where additivity not in {ADDITIVITY}), "
        f"count(*) filter (where additivity_basis not in {BASIS}) from new_dim_indicator",
    )
    if any(bad):
        failures.append(f"dim_indicator: additivity or basis outside the accepted values {bad}")

    show(
        con,
        "select additivity, additivity_basis, count(*) as measures from new_dim_indicator "
        "where not is_special group by all order by all",
        "additivity by value and basis (activated measures)",
    )
    multi = scalar(con, "select count(*) from new_dim_indicator where frequency = '_U' and not is_special")[0]
    print(f"\nfrequency '_U' (several frequencies, or none) on activated measures: {multi}")
    show(
        con,
        "select frequencies, count(*) as measures from new_dim_indicator where frequency = '_U' and not is_special "
        "group by all order by measures desc limit 10",
        "frequencies of those measures",
    )
    show(
        con,
        "select source_system, count(*) as measures, count(*) filter (where additivity = 'unknown') as unknown, "
        "round(count(*) filter (where additivity = 'unknown') / count(*), 3) as unknown_share "
        "from new_dim_indicator where not is_special group by all order by unknown desc, source_system limit 20",
        "per source: unknown share (top 20 by unknown measures)",
    )
    show(
        con,
        "select source_system, count(*) as measures from new_dim_indicator where not is_special "
        "group by all having count(*) filter (where additivity = 'unknown') = 0 order by 1",
        "sources with no unknown measure",
    )
    show(
        con,
        "select measure_key, unit_key, conformed_unit_key, additivity, additivity_basis, frequencies, name_en "
        "from new_dim_indicator where additivity_basis = 'declared' order by source_system, measure_key limit 40",
        "declared measures (first 40)",
    )
    unmatched = show(
        con,
        "select a.source_system, a.measure_key_pattern from new_indicator_additivity as a "
        "where not exists (select 1 from new_dim_indicator as i where i.source_system = a.source_system "
        "and i.measure_key like coalesce(nullif(a.measure_key_pattern, ''), '%')) order by 1, 2",
        "declared patterns that match no activated measure (informational: the KPI's measure is not activated)",
    )
    print(f"({len(unmatched)} patterns)")

    missing_sources = show(
        con,
        "select distinct i.source_system from new_dim_indicator as i "
        "left join r2.gold.dim_source as s on i.source_system = s.source_system "
        "where s.source_system is null order by 1",
        "source_system of dim_indicator not in production dim_source (only '_U' expected before PR 3 is built)",
    )
    missing_units = show(
        con,
        "select distinct coalesce(i.unit_key, '_U') as unit_key from new_dim_indicator as i "
        "left join r2.gold.dim_unit as u on coalesce(i.unit_key, '_U') = u.unit_key "
        "where u.unit_key is null order by 1",
        "unit_key of dim_indicator not in production dim_unit (only '_U' expected before PR 3 is built)",
    )
    if {r[0] for r in missing_sources} - {"_U"}:
        warnings.append("dim_indicator: a source_system missing from production dim_source")
    if {r[0] for r in missing_units} - {"_U"}:
        warnings.append("dim_indicator: a unit_key missing from production dim_unit")

    for test, severity in TESTS.items():
        sql = local((COMPILED / "tests" / f"{test}.sql").read_text(encoding="utf-8"))
        found = show(con, sql, f"test {test} ({severity})")
        print(f"({len(found)} rows)")
        if found:
            (failures if severity == "error" else warnings).append(f"test {test}: {len(found)} rows")

    print("\n== result")
    for warning in warnings:
        print(f"WARN {warning}")
    for failure in failures:
        print(f"FAIL {failure}")
    print("all error checks passed" if not failures else f"{len(failures)} checks failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
