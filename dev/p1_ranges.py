"""Ranges of the KPIs that have no value-range bound (#3609, before P1 PR 6); read-only, deleted before the PR.

For every defined KPI x source without a bound, per measure: rows, min, max, count of values <= 0, the Poland latest
value and the areas of the min and max, from the rows gold.publish exports (warehouse/kpi.py). Printed in the log."""

from __future__ import annotations

from pathlib import Path
import re
import sys

import duckdb

COLS = [
    "kpi",
    "source",
    "measure",
    "unit",
    "rows",
    "min",
    "max",
    "nonpos",
    "pl_latest",
    "pl_date",
    "max_geo",
    "min_geo",
]


def bounds() -> set[tuple[str, str]]:
    """(kpi, source) pairs that have any bound in warehouse/macros/value_range/."""
    found = set()
    for f in Path("warehouse/macros/value_range").glob("*.sql"):
        for kpi in re.findall(r"\[\s*'([a-z0-9_]+)'\s*,\s*'[^']*'\s*,", f.read_text()):
            found.add((kpi, f.stem))
    return found


def main() -> int:
    from ingestion.common.r2 import catalog
    from warehouse import kpi

    cat = catalog()
    defined = kpi.defined()
    read = kpi.read(cat, "gold", defined, waits=())
    if read["inputs"] is None:
        print(read)
        return 1
    tables = kpi.rows(read["inputs"], defined)
    con = duckdb.connect()
    covered = bounds()
    rows = []
    for c, t in sorted(tables.items()):
        con.register("t", t)
        for row in con.sql(
            """
            select source_system, measure_key, any_value(unit) as unit, count(*) as n, min(value) as lo,
                max(value) as hi, count(*) filter (where value <= 0) as nonpos,
                arg_max(value, date_key) filter (where geography_key = 'PL') as pl_latest,
                max(date_key) filter (where geography_key = 'PL') as pl_date,
                arg_max(geography_key, value) as hi_geo, arg_min(geography_key, value) as lo_geo
            from t group by all order by all
            """
        ).fetchall():
            if (c, row[0]) not in covered:
                rows.append([c, *row])
    print("RANGES_BEGIN")
    for r in rows:
        print("\t".join("" if x is None else str(x) for x in r))
    print("RANGES_END", len(rows), len({r[0] for r in rows}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
