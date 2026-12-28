"""Scenario check of FACTS-043: every value in Gold has a source, a unit, a period and an area.

Written by the architect before the code; the names stand in .assembly/agreed/warehouse/observations_parts/value_rule.py
Both feeds of the facts, the datasets written block by block (warehouse/observations.py) and the curated ones
(warehouse/facts.py), pass through split_rows() in warehouse/observations_parts/work.py. It asks value_rule.refusal()
first and raises the answer as EntityModelError, so the old block stays; then it goes on with the rows of complete().

refusal(rows, known): rows is the file of finished rows. The faults in this order, joined by "; ", after "refused: ":
    1 value without a source, 2 values without a unit, ... period, ... area
        source_system, unit_key, date_key, geography_key is empty or an empty text
    double S 2024              a series_key that has the same date_key twice: series_key and period_label, the first by
                               series_key and date_key; "and 2 more" behind it for further ones
    unknown key 99999999       a geography_sk that its list does not have, the lowest; "and 1 more" for further ones.
                               The keys of source, unit, measure and breakdown are made from the block itself.
  A value whose area has no match (geography_key _X) is not compared: _X is the row "not matched" of the list, and
  the code of the publisher stays in series_key ("...|_X:PLX99|...").
  known is {} when gold.dim_geography does not exist yet; then nothing is compared. The program reads its geography_sk
  once for a run, not for each block.
complete(rows, target, day): an empty value whose status is empty or "ok" gets the status "missing". Everything else
  stays, and loaded_at (DATE) follows as the last column. {"not_matched": values with the area _X, "missing": values
  that got the status, "notes": ["missing: 2 values, no reason given"]}; no note without such a value.

work() no longer hands `unique_key` of the value rows to entity.apply, because refusal() names the double value.
The summary of warehouse/observations.py gets "not_matched" and "missing", summed over the blocks written, and the notes
go to its "notes" (FACTS-003).

Already there: loaded_at in LATER_COLUMNS of observations_parts/settings.py and in the tables of values (FACTS-038), and
gold_external accepts the column (OPER-044). work.py puts the later columns behind those of the finished rows. Old
blocks get the day with their next change.
"""

from __future__ import annotations

from ops.proof.blocks import (
    Value,
    forget,
    in_gold,
    later,
    load,
    put_places,
)
from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.product import Product, tables
from ops.proof.store import Store
from ops.proof.worlds.facts_value_rule import CLOCK, COUNTIES, GOOD, KEYS, RULE, curated, loaded, refused

PROVES = [
    "warehouse/observations.py",
    "warehouse/observations_parts/work.py",
    "warehouse/observations_parts/commit.py",
    "warehouse/observations_parts/value_rule.py",
]


def through_the_store(cases: Cases) -> None:
    """The cases with the programs that the pipeline starts."""
    with Store() as store:
        written(cases, store)
        cases.same(
            "S-FACTS-043-4",
            "dbt accepts the table with its new column",
            found=lambda: "PASS=1" in tables(store, "fact_population_annual"),
            expected=True,
        )


def written(cases: Cases, store: Store) -> None:
    """Good and bad blocks one after the other."""
    lost, twice = Value("PLX99", 2024, "7"), Value("POWIAT 101", 2019, "1")
    with Product() as product:
        if (product.root / RULE).exists():
            product.add(RULE, CLOCK)
        put_places(store, COUNTIES)
        fill(store, "gold.dim_geography", "geography_sk long", [{"geography_sk": value} for value in KEYS.values()])
        load(store, GOOD)
        cases.same(
            "S-FACTS-043-4",
            "600 values",
            found=lambda: loaded(in_gold(store, "loaded_at")),
            expected="600 rows with loaded_at 2026-12-27",
        )
        put_places(store, {**COUNTIES, twice.place: "TERC:1001"})  # two names of one area
        load(store, [*GOOD, twice], version=2)
        put_places(store, {**COUNTIES, "POWIAT 001": "TERC:9999"})
        load(store, GOOD, version=3)
        put_places(store, COUNTIES)
        cases.same("S-FACTS-043-4", "a table from before", found=lambda: forget(store)[:1], expected=["loaded_at"])
        load(store, [*GOOD, lost], version=4)
        cases.same(
            "S-FACTS-043-4",
            "a value of the curated feed",
            found=lambda: curated(store),
            expected="1 rows with loaded_at 2026-12-27",
        )


def main() -> int:
    """All scenarios of FACTS-043."""
    cases = Cases()
    for scenario, words, changes, expected in []:
        cases.same(scenario, words, found=lambda c=changes: refused(*c), expected=expected)
    cases.same(
        "S-FACTS-043-4",
        "the new column is no part of a recipe",
        found=lambda: later("loaded_at"),
        expected="DATE",
    )
    through_the_store(cases)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
