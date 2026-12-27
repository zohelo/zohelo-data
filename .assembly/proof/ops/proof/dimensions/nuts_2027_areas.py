"""Scenario check of DIM-025: gold.dim_geography shows a region that is new in NUTS 2027 as a region of 2027.

Written by the architect before the code. The list nuts_pl gets rows with the relation "from_2027" (DIM-019). Such a row
is an area with

    level_name   nuts<NUTS level>_2027, so nuts1_2027, nuts2_2027, nuts3_2027
    level        the number that a former code of the same NUTS level has: 2, 3 and 5
    parent_key   empty
    country_key  PL

The column valid_from of the list is not needed here. The areas of today, built from the tables of
ops/proof/geography.py, are kept in ops/proof/samples/dimensions/areas_before.csv; new columns are allowed.
"""

from __future__ import annotations

import csv
import io

from ops.proof.cases import Cases
from ops.proof.geography import nuts_2027, put_parents
from ops.proof.product import tables
from ops.proof.store import Store, sample

PROVES = ["warehouse/models/gold/poc_dim_geography.sql"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
ADDED = [
    nuts_2027("PL61A", "Bydgoski", "BDL:040410600000"),
    nuts_2027("PL6A", "Region of a sample", "TERC:04"),
    nuts_2027("PLA", "Macroregion of a sample", "NUTS:PL6"),
]


def area(store: Store, code: str) -> str:
    row = next(row for row in store.rows("gold.dim_geography") if row["geography_key"] == f"NUTS:{code}")
    parent = row["parent_key"] or "none"
    return (
        f"level name {row['level_name']}, level {row['level']}, parent {parent}, country {row['country_key']}, "
        f"relation {row['nuts_relation']} {row['nuts_related_keys']}"
    )


def differences(store: Store) -> str:
    """The areas of before against those of now, without the three added ones."""
    before = {
        row["geography_key"]: row
        for row in csv.DictReader(io.StringIO(sample("dimensions", "areas_before.csv").decode()))
    }
    now = {row["geography_key"]: row for row in store.rows("gold.dim_geography")}
    new = {f"NUTS:{row['nuts_code']}" for row in ADDED}
    called = sorted(now[name]["level_name"] for name in new & now.keys())
    wrong = [
        key for key in before if key not in now or before[key] != {name: _text(now[key][name]) for name in before[key]}
    ]
    wrong += sorted(now.keys() - before.keys() - new)
    first = f": {wrong[0]}" if wrong else ""
    return f"{len(before)} areas, {len(wrong)} differences{first}, beside them {', '.join(called)}"


def _text(value: object) -> str:
    return "" if value is None else str(value)


def main() -> int:
    cases = Cases()
    with Store() as store:
        put_parents(store, ADDED)
        cases.same(
            "S-DIM-025-1",
            "from_2027, level 3",
            found=lambda: tables(store, "poc_dim_geography") and area(store, "PL61A"),
            expected="level name nuts3_2027, level 5, parent none, country PL, relation from_2027 BDL:040410600000",
        )
        for code, words in (("PL6A", "nuts2_2027, level 3"), ("PLA", "nuts1_2027, level 2")):
            related = next(row["related_keys"] for row in ADDED if row["nuts_code"] == code)
            cases.same(
                "S-DIM-025-1",
                f"from_2027, level {len(code) - 2}",
                found=lambda c=code: area(store, c),
                expected=f"level name {words}, parent none, country PL, relation from_2027 {related}",
            )
        cases.same(
            "S-DIM-025-2",
            "all areas",
            found=lambda: differences(store),
            expected="212 areas, 0 differences, beside them nuts1_2027, nuts2_2027, nuts3_2027",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
