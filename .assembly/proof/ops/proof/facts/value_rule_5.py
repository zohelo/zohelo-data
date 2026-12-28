"""Scenario check of FACTS-044: every value in Gold has a source, a unit, a period and an area.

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
    MEASURE,
    Value,
    in_gold,
    load,
    put_places,
    reasons,
)
from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.product import Product, key
from ops.proof.store import Store
from ops.proof.worlds.facts_value_rule import CLOCK, COUNTIES, GOOD, KEYS, RULE, refused, stays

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


def written(cases: Cases, store: Store) -> None:
    """Good and bad blocks one after the other."""
    lost, twice = Value("PLX99", 2024, "7"), Value("POWIAT 101", 2019, "1")
    with Product() as product:
        if (product.root / RULE).exists():
            product.add(RULE, CLOCK)
        put_places(store, COUNTIES)
        fill(store, "gold.dim_geography", "geography_sk long", [{"geography_sk": value} for value in KEYS.values()])
        done = load(store, GOOD)
        cases.same(
            "S-FACTS-044-4",
            "the report about a good block",
            found=lambda: (done["built"], done["failed"], done["not_matched"], done["missing"], done["notes"]),
            expected=(1, 0, 0, 0, []),
        )
        put_places(store, {**COUNTIES, twice.place: "TERC:1001"})  # two names of one area
        double = load(store, [*GOOD, twice], version=2)
        cases.same(
            "S-FACTS-044-2",
            "two names of one area, both with 2019",
            found=lambda: (reasons(double), stays(store)),
            expected=(
                [f"refused: double {MEASURE}|TERC:1001|{{}} rok - dane roczne - rok 2019"],
                "old block stays",
            ),
        )
        put_places(store, {**COUNTIES, "POWIAT 001": "TERC:9999"})
        unknown = load(store, GOOD, version=3)
        cases.same(
            "S-FACTS-044-2",
            "an area that the list does not have, in the store",
            found=lambda: (reasons(unknown), stays(store)),
            expected=([f"refused: unknown key {key('geography', 'TERC:9999')}"], "old block stays"),
        )
        put_places(store, COUNTIES)
        kept = load(store, [*GOOD, lost], version=4)
        cases.same(
            "S-FACTS-044-2",
            "area code PLX99",
            found=lambda: (
                f"{sum('|_X:PLX99' in row['series_key'] for row in in_gold(store, 'series_key', 'geography_key'))} "
                f"value kept, not matched: {kept['not_matched']}",
                sorted({row["geography_key"] for row in in_gold(store, "geography_key")})[-1],
            ),
            expected=("1 value kept, not matched: 1", "_X"),
        )


def main() -> int:
    """All scenarios of FACTS-044."""
    cases = Cases()
    for scenario, words, changes, expected in []:
        cases.same(scenario, words, found=lambda c=changes: refused(*c), expected=expected)
    through_the_store(cases)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
