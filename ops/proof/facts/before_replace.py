"""Scenario check of FACTS-003: a block of values is checked before it replaces the old one.

Written by the architect before the code. warehouse/observations.py stays the program that is started; this issue
changes warehouse/observations_parts/work.py, which makes the files of a block, and commit.py, which replaces the old
ones. It asks the functions of the place "before_replace" through warehouse/build_parts/places.py (OPER-014, agreed):

    before_replace(table, new, source)  ->  (True, notes) or (False, "<name>: <reason>")
    a function that breaks off          ->  (False, "<name> failed: <error>")

- work() asks after its own checks and before it uploads anything, once for each table of values that the block goes to:
  its subject facts ("gold.fact_population_annual") and "gold.<source>_observations". The lists that belong to the
  block (series, measures, breakdowns, areas) are not asked about.
- new is the path of the file that would be uploaded, source the list of paths of the clean files the block was made
  from. All of them are paths of files on this machine. A source without `local_input` reads its clean files from the
  store: they are fetched first, but only when places.functions("before_replace") names a function.
- After the first "no" nothing of the block is uploaded or replaced, in any table. The block is a rejected block like
  one that breaks a rule of its own: "rejected_blocks" of the summary holds the words of the function, and it is not
  tried again until its files or rules change.
- A check that broke off says nothing about the block. The block is a failed one: "failed_blocks" holds
  "check failed: <name> failed: <error>", the run ends as "failures" with the exit code of today, and the next run
  tries the block again. The first word of the answer up to ":" ends with " failed" in this case only.
- Notes go to the new list "notes" of the summary as "<table>: <notes>"; without a note the list is empty.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ops.proof.blocks import SOURCE, Value, answers, in_gold, load, put_places, reasons, write
from ops.proof.cases import Cases
from ops.proof.product import Product
from ops.proof.store import Store

PROVES = ["warehouse/observations.py", "warehouse/observations_parts/work.py", "warehouse/observations_parts/commit.py"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
PLACES = {"POLSKA": "PL", "DOLNOŚLĄSKIE": "TERC:02", "KUJAWSKO-POMORSKIE": "TERC:04"}


def values(first: int) -> list[Value]:
    """Three areas in two years."""
    return [Value(name, year, str(first + n)) for n, name in enumerate(PLACES) for year in (2023, 2024)]


def held(store: Store) -> list[tuple[str, float]]:
    """Unit and number of every fact."""
    return [(row["unit_key"], row["value"]) for row in in_gold(store, "unit_key", "value")]


def expected(first: int, unit: str) -> list[tuple[str, float]]:
    """What stands in Gold when the block of `values(first)` is there."""
    return [(unit, float(value.number)) for value in values(first)]


def in_words(store: Store, old: list[tuple[str, float]], new: list[tuple[str, float]]) -> str:
    """Which block stands in Gold."""
    found = sorted(held(store))
    kind = "old values stay" if found == sorted(old) else "new values" if found == sorted(new) else "other values"
    return f"{len(found)} {kind}"


def questions(asked: Path) -> list[Any]:
    """What the function was asked, and the file is empty again."""
    lines = asked.read_text(encoding="utf-8").splitlines() if asked.exists() else []
    asked.unlink(missing_ok=True)
    return [json.loads(line) for line in lines]


def main() -> int:
    """All scenarios of FACTS-003."""
    cases = Cases()
    first, second = expected(100, "osoba"), expected(200, "tys. osób")
    with Store() as store, Product() as product:
        put_places(store, PLACES)
        asked = answers(product, (True, "1 unit read"))
        done = load(store, values(100))
        cases.same(
            "S-FACTS-003-1",
            "the function gets the name of the table, the new block and the values it was made from",
            found=lambda: questions(asked),
            expected=[["gold.fact_population_annual", 6, 6, True]],
        )
        cases.same(
            "S-FACTS-003-1",
            "a yes with a note",
            found=lambda: (in_words(store, [], first), done.get("notes")),
            expected=("6 new values", ["gold.fact_population_annual: 1 unit read"]),
        )

        answers(product, (False, "unit_rule: unit changed"))
        refused = load(store, values(200), "tys. osób", version=2)
        cases.same(
            "S-FACTS-003-1",
            "6 values with another unit",
            found=lambda: in_words(store, first, second),
            expected="6 old values stay",
        )
        cases.same(
            "S-FACTS-003-1",
            "the reason in the report",
            found=lambda: (refused["rejected"], reasons(refused), refused["failed"], refused["result"]),
            expected=(1, ["unit_rule: unit changed"], 0, "complete"),
        )
        cases.same(
            "S-FACTS-003-1",
            "the lists of the block stay too",
            found=lambda: [row["unit_key"] for row in store.rows(f"gold.{SOURCE}_measures", "unit_key")],
            expected=["osoba"],
        )

        answers(product, (False, "unit_rule failed: ValueError: no list of units"))
        broken = load(store, values(200), "tys. osób", version=3)
        cases.same(
            "S-FACTS-003-3",
            "error in the check",
            found=lambda: (
                f"old block {'kept' if in_words(store, first, second) == '6 old values stay' else 'gone'}, "
                f'"{reasons(broken)[0].split(":")[0]}"'
            ),
            expected='old block kept, "check failed"',
        )
        cases.same(
            "S-FACTS-003-3",
            "the words of the report",
            found=lambda: reasons(broken),
            expected=["check failed: unit_rule failed: ValueError: no list of units"],
        )
        cases.same(
            "S-FACTS-003-3",
            "the run ends badly",
            found=lambda: (broken["failed"], broken["rejected"], broken["result"], broken["exit"]),
            expected=(1, 0, "failures", 2),
        )

        answers(product, None)
        again = write(store)
        cases.same(
            "S-FACTS-003-2",
            "6 values, no function: the block whose check broke off is written in the next run",
            found=lambda: (in_words(store, first, second), again["built"], again.get("notes")),
            expected=("6 new values", 1, []),
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
