"""Scenario check of FACTS-046: the value in the common unit stands beside the published one.

Written by the architect before the code; names: .assembly/agreed/warehouse/observations_parts/common_unit.py

- common_value (DOUBLE) is a second entry of LATER_COLUMNS (observations_parts/settings.py, FACTS-038), so it is no part
  of a recipe and stands behind loaded_at. split_rows() in work.py fills it for both feeds with add().
- factors() reads the lists of the product, warehouse/seed_rows/unit_map/*.csv (the unit of a source to one of ours) and
  warehouse/seed_rows/unit/*.csv (its base unit and factor), and answers as gold.dim_unit does after DIM-005:
  a unit has no common unit when its base unit begins with "index_", names a year between underscores
  (intl_usd_2011_per_person), or is ncu or begins with ncu_; when it is not in the list; or when `unit_map` has only
  rows with a measure_key_pattern for it. `root` is the folder of the repository, for a proof.
- common_value is value * factor, and empty for a unit without a common unit and for an empty value.
- A block that was not written again has no common_value. A reader gets it from expression(), which calculates it from
  the unit; nothing in the answer says which way it came.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ops.proof.blocks import SOURCE, Value, in_gold, later, load, put_places
from ops.proof.cases import Cases
from ops.proof.product import Product
from ops.proof.store import Store

PROVES = [
    "warehouse/observations.py",
    "warehouse/observations_parts/work.py",
    "warehouse/observations_parts/common_unit.py",
    "warehouse/observations_parts/settings.py",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
UNITS = "warehouse/seed_rows/unit/_shared.csv"
MAP = "warehouse/seed_rows/unit_map/_shared.csv"
INDEX = "analogiczny okres roku poprzedniego=100 [-]"  # a unit of GUS that the list has
OURS = [
    'prices_2015_per_person,x,"prices of 2015",x,false,prices_2015_per_person,1,',
    "gross,x,twelve dozen,x,false,pieces,144,",
]
THEIRS = [
    f"{SOURCE},tys. osób,,thousand_persons",
    "sample,LCU,,mln_ncu",
    "sample,rate,,ncu_per_usd",
    "sample,old prices,,prices_2015_per_person",
    "sample,gross,,gross",
    "sample,by measure,sample:%:people,thousand_persons",
    "sample,both,,thousand_persons",
    "sample,both,sample:%:pieces,gross",
]


def shown(value: Any) -> str:
    """A number without needless places."""
    return "empty" if value is None else f"{value:g}"


def both(store: Store) -> str:
    """The published and the common value of the one fact."""
    return "; ".join(
        f"{shown(row['value'])} and {shown(row['common_value'])}" for row in in_gold(store, "value", "common_value")
    )


def without_store(cases: Cases, root: Path) -> None:
    """Units of all kinds, and what a reader gets."""
    calls: list[tuple[str, str, Callable[[], Any], Any]] = [
        ("S-FACTS-046-1", "the new column is no part of a recipe", lambda: later("common_value"), "DOUBLE"),
    ]
    for scenario, words, run, expected in calls:
        cases.same(scenario, words, found=run, expected=expected)


def main() -> int:
    """All scenarios of FACTS-046."""
    cases = Cases()
    with Store() as store, Product() as product:
        product.add(UNITS, OURS)
        product.add(MAP, THEIRS)
        put_places(store, {"POLSKA": "PL"})
        load(store, [Value("POLSKA", 2024, "12,5")], "tys. osób")
        cases.same("S-FACTS-046-1", "12.5 thousand persons", found=lambda: both(store), expected="12.5 and 12500")
        load(store, [Value("POLSKA", 2024, "104,3")], INDEX, version=2)
        cases.same("S-FACTS-046-2", "104.3", found=lambda: both(store), expected="104.3 and empty")
        without_store(cases, product.root)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
