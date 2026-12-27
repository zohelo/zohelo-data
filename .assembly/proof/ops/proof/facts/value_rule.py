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

loaded_at is the first entry of a new list LATER_COLUMNS = [("loaded_at", "DATE")] in observations_parts/settings.py.
FACT_COLUMNS stays as it is: it is part of the recipe of every block, and a new column there would write all blocks
again at once. Old blocks get the day with their next change. observations_parts/blocks.py makes and evolves the tables
of values (ensure_fact, and ensure_table for "observations") with their columns and LATER_COLUMNS behind them.
warehouse/macros/materializations/gold_external.sql refuses a table whose columns are not those of _facts.yml; it
accepts loaded_at and common_value (FACTS-006), whether a table has them already or not.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
import importlib
from pathlib import Path
import tempfile
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ops.proof.blocks import (
    MEASURE,
    SOURCE,
    Value,
    forget,
    in_gold,
    later,
    load,
    program,
    put_places,
    reasons,
    summary,
)
from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.observations import observation, put_observations
from ops.proof.product import Product, key, tables
from ops.proof.store import Store

PROVES = [
    "warehouse/observations.py",
    "warehouse/observations_parts/work.py",
    "warehouse/observations_parts/commit.py",
    "warehouse/observations_parts/value_rule.py",
    "warehouse/observations_parts/settings.py",
    "warehouse/observations_parts/blocks.py",
    "warehouse/macros/materializations/gold_external.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
RULE = "warehouse/observations_parts/value_rule.py"
DAY = date(2026, 12, 27)
CLOCK = ["", "", "def today() -> date:", "    return date(2026, 12, 27)"]
COUNTIES = {f"POWIAT {n:03}": f"TERC:{1000 + n}" for n in range(1, 101)}
KEYS = {name: key("geography", code) for name, code in COUNTIES.items()}
GOOD = [Value(name, year, str(year)) for name in COUNTIES for year in range(2019, 2025)]
TYPES = {"date_key": pa.date32(), "value": pa.float64(), "geography_sk": pa.int64()}
INDICATOR = "measure_key, indicator_sk long, source_sk long, subject_area, source_system, feed, is_special flag"


def rows(*changes: dict[str, Any], number: int = 600) -> list[dict[str, Any]]:
    """Good rows as they stand before they are written; the first ones with these changes."""
    given = [
        {
            "series_key": f"S{n:03}", "date_key": date(2024, 1, 1), "value": 1.0, "unit_key": "osoba",
            "observation_status_key": "ok", "geography_key": "PL", "geography_sk": 7, "source_system": SOURCE,
            "period_label": "2024",
        }
        for n in range(number)
    ]  # fmt: skip
    return [{**row, **(changes[n] if n < len(changes) else {})} for n, row in enumerate(given)]


def on_file(given: list[dict[str, Any]], run: Callable[[Any, Path, Path], Any]) -> Any:
    """What the program says about these rows in a file."""
    rule = importlib.import_module("warehouse.observations_parts.value_rule")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "rows.parquet"
        schema = pa.schema([(name, TYPES.get(name, pa.string())) for name in given[0]])
        pq.write_table(pa.Table.from_pylist(given, schema=schema), path)
        return run(rule, path, Path(folder) / "new.parquet")


def refused(*changes: dict[str, Any], known: tuple[int, ...] = (7,)) -> str:
    """The answer to 600 rows with these changes."""
    lists = {"geography_sk": set(known)} if known else {}
    return str(on_file(rows(*changes), lambda rule, path, _: rule.refusal(path, lists)))


def completed(*changes: dict[str, Any]) -> tuple[Any, list[Any], list[str]]:
    """The report about three rows, number and status of each, and the columns that came."""
    given = rows(*changes, number=3)

    def run(rule: Any, path: Path, target: Path) -> Any:
        said = rule.complete(path, target, DAY)
        new = pq.read_table(target)
        found = sorted(new.to_pylist(), key=lambda row: str(row["series_key"]))
        return said, [(row["value"], row["observation_status_key"]) for row in found], new.column_names[len(given[0]) :]

    return tuple(on_file(given, run))


def in_words(said: dict[str, Any], values: list[Any], _: list[str]) -> str:
    """The code of the first value, and the note."""
    return f'{values[0][1]}, "{said["notes"][0].split(", ")[-1]}"'


def loaded(found: list[dict[str, Any]]) -> str:
    """How many rows have which day of loading."""
    return ", ".join(
        f"{sum(row['loaded_at'] == day for row in found)} rows with loaded_at {day}"
        for day in sorted({row["loaded_at"] for row in found})
    )


def stays(store: Store) -> str:
    """Whether the 600 good values are still those in Gold."""
    found = sorted((row["geography_sk"], row["value"]) for row in in_gold(store, "geography_sk", "value"))
    return "old block stays" if found == sorted((KEYS[v.place], float(v.number)) for v in GOOD) else "other values"


def curated(store: Store) -> str:
    """A curated block of one value, written by the other feed."""
    put_observations(store, [observation("sample", geography_key="TERC:1001")])
    row = {"measure_key": "sample:sample:value", "indicator_sk": 1, "source_sk": 2, "subject_area": "population"}
    fill(
        store,
        "gold.dim_indicator",
        INDICATOR,
        [{**row, "source_system": "sample", "feed": "curated", "is_special": False}],
    )
    done = summary(program(store, "platform", "gold.facts"), "curated-gold-facts")
    found = [row for row in in_gold(store, "source_system", "loaded_at") if row["source_system"] == "sample"]
    return loaded(found) if done["result"] == "complete" else str(done["rejected_blocks"] or done["failed_blocks"])


def through_the_store(cases: Cases) -> None:
    """The cases with the programs that the pipeline starts."""
    with Store() as store:
        written(cases, store)
        cases.same(
            "S-FACTS-005-4",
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
        done = load(store, GOOD)
        cases.same(
            "S-FACTS-005-4",
            "600 values",
            found=lambda: loaded(in_gold(store, "loaded_at")),
            expected="600 rows with loaded_at 2026-12-27",
        )
        cases.same(
            "S-FACTS-005-4",
            "the report about a good block",
            found=lambda: (done["built"], done["failed"], done["not_matched"], done["missing"], done["notes"]),
            expected=(1, 0, 0, 0, []),
        )
        put_places(store, {**COUNTIES, twice.place: "TERC:1001"})  # two names of one area
        double = load(store, [*GOOD, twice], version=2)
        cases.same(
            "S-FACTS-005-2",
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
            "S-FACTS-005-5",
            "an area that the list does not have, in the store",
            found=lambda: (reasons(unknown), stays(store)),
            expected=([f"refused: unknown key {key('geography', 'TERC:9999')}"], "old block stays"),
        )
        put_places(store, COUNTIES)
        cases.same("S-FACTS-005-4", "a table from before", found=lambda: forget(store)[:1], expected=["loaded_at"])
        kept = load(store, [*GOOD, lost], version=4)
        cases.same(
            "S-FACTS-005-3",
            "area code PLX99",
            found=lambda: (
                f"{sum('|_X:PLX99' in row['series_key'] for row in in_gold(store, 'series_key', 'geography_key'))} "
                f"value kept, not matched: {kept['not_matched']}",
                sorted({row["geography_key"] for row in in_gold(store, "geography_key")})[-1],
            ),
            expected=("1 value kept, not matched: 1", "_X"),
        )
        cases.same(
            "S-FACTS-005-4",
            "a value of the curated feed",
            found=lambda: curated(store),
            expected="1 rows with loaded_at 2026-12-27",
        )


def main() -> int:
    """All scenarios of FACTS-005."""
    cases = Cases()
    empty: dict[str, Any] = {"value": None, "observation_status_key": None}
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
        (
            "S-FACTS-005-5",
            "geography_sk 99999999",
            [{"geography_sk": 99999999}] * 2,
            "refused: unknown key 99999999",
        ),
        (
            "S-FACTS-005-5",
            "two unknown keys",
            [{"geography_sk": 9}, {"geography_sk": -8}],
            "refused: unknown key -8 and 1 more",
        ),
        ("S-FACTS-005-3", "no match is no unknown key", [{"geography_key": "_X", "geography_sk": 9}], ""),
        ("S-FACTS-005-4", "600 good rows", [], ""),
    ]:
        cases.same(scenario, words, found=lambda c=changes: refused(*c), expected=expected)
    cases.same("S-FACTS-005-5", "no list yet", found=lambda: refused({"geography_sk": 9}, known=()), expected="")
    secret = {"value": None, "observation_status_key": "confidential"}
    cases.same(
        "S-FACTS-005-6",
        "empty, no code",
        found=lambda: in_words(*completed(empty)),
        expected='missing, "no reason given"',
    )
    cases.same(
        "S-FACTS-005-6",
        "an empty value with a code keeps it",
        found=lambda: completed(empty, secret),
        expected=(
            {"not_matched": 0, "missing": 1, "notes": ["missing: 1 value, no reason given"]},
            [(None, "missing"), (None, "confidential"), (1.0, "ok")],
            ["loaded_at"],
        ),
    )
    cases.same(
        "S-FACTS-005-6",
        "a 0 is a value, two empty ones are not",
        found=lambda: completed({"value": 0.0}, empty, {"value": None})[:2],
        expected=(
            {"not_matched": 0, "missing": 2, "notes": ["missing: 2 values, no reason given"]},
            [(0.0, "ok"), (None, "missing"), (None, "missing")],
        ),
    )
    cases.same(
        "S-FACTS-005-4",
        "the new column is no part of a recipe",
        found=lambda: later("loaded_at"),
        expected="DATE",
    )
    through_the_store(cases)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
