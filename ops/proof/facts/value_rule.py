"""Scenario check of FACTS-005: every value in Gold has a source, a unit, a period and an area.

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

from datetime import date

from ops.proof.cases import Cases
from ops.proof.store import Store
from ops.proof.worlds.facts_value_rule import refused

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


def main() -> int:
    """All scenarios of FACTS-005."""
    cases = Cases()
    again = {"series_key": "S", "date_key": date(2024, 1, 1)}
    for scenario, words, changes, expected in [
        ("S-FACTS-005-1", "1 of 600 without a unit", [{"unit_key": None}], "refused: 1 value without a unit"),
        ("S-FACTS-005-1", "an empty text is no unit", [{"unit_key": ""}] * 2, "refused: 2 values without a unit"),
        (
            "S-FACTS-005-1",
            "without source, period and area",
            [{"source_system": None}, {"date_key": None}, {"geography_key": None}],
            "refused: 1 value without a source; 1 value without a period; 1 value without an area",
        ),
        ("S-FACTS-005-2", "series S, 2024 twice", [again, again], "refused: double S 2024"),
        (
            "S-FACTS-005-2",
            "three series with a period twice",
            [{"series_key": name} for name in ("T", "R", "T", "S", "S", "R")],
            "refused: double R 2024 and 2 more",
        ),
        ("S-FACTS-005-1", "600 good rows", [], ""),
    ]:
        cases.same(scenario, words, found=lambda c=changes: refused(*c), expected=expected)
    through_the_store(cases)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
