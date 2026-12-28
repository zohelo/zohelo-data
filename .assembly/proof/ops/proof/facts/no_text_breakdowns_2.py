"""Scenario check of FACTS-047: no table of facts holds a breakdown as text, and every number is still the same.

Written by the architect before the code. warehouse/facts.py stays the program that is started; this issue changes
work() in warehouse/facts_parts/write.py, which makes the file of one curated block. Today no fact has a text column
any more; what is missing is the comparison that proves each block and a guard that keeps it so. write.py gets

text_columns(names) -> list[str]
    the names that begin with "breakdown" and are not breakdown_sk, in their order
differences(build, rows) -> list[str]
    build: the files of the build step, where the breakdown is text (breakdown_json); rows: the file of finished rows,
    where it is a key. A value is found again by series_key (measure | area | breakdown text, as poc_series_key() in
    warehouse/macros/poc_blocks.sql writes it) and date_key. One text for each value that is not the same, in the order
    of series and day: "<series_key> 2024-01-01: 5 before, 6 after", with "nothing" for a value that only one side has.
    Numbers are printed with up to 15 digits and without needless places (Python's f"{value:.15g}").

work() asks both for the finished rows, before anything is uploaded:
- a text column refuses the block: "text column: breakdown_json"
- a difference refuses the block: "stopped: 25 differences, 20 shown" ("stopped: 1 difference, 1 shown"), and the first
  20 are printed, one line each: "difference: <text>"
- else it prints "<block model>: 0 differences in 7 values"
A refused block is a rejected one as today, so its old version stays and the run ends with 1. The macro
poc_breakdown_ctes() reads the text of the build steps and writes only keys, codes and labels; it stays as it is.
"""

from __future__ import annotations

import re

from ops.proof.cases import Cases
from ops.proof.observations import observation
from ops.proof.product import Product
from ops.proof.store import Store
from ops.proof.worlds.facts_no_text_breakdowns import (
    AGE,
    PROJECTION,
    before,
    changed,
    compare,
    compared,
    many,
    numbers,
    published,
    write,
)

PROVES = ["warehouse/facts.py", "warehouse/facts_parts/write.py", "warehouse/macros/poc_breakdown.sql"]


def main() -> int:
    """All scenarios of FACTS-047."""
    cases = Cases()
    rows = published()
    with Store() as store, Product() as product:
        _done, _printed = write(store, rows)

        original = product.read(PROJECTION)
        changed(product, "b.measure_key like '%:young'")
        stopped, said = write(store, rows)
        cases.same(
            "S-FACTS-047-3",
            "1 value",
            found=lambda: re.sub(r": \d+ differences?", "", stopped["rejected_blocks"][0]["error"]),
            expected="stopped, 1 shown",
        )
        cases.same(
            "S-FACTS-047-3",
            "the words of the report",
            found=lambda: ([block["error"] for block in stopped["rejected_blocks"]], compared(said), stopped["exit"]),
            expected=(
                ["stopped: 1 difference, 1 shown"],
                [f"difference: sample:sample:young|PL|{AGE} 2025-01-01: 12.5 before, 13.5 after"],
                1,
            ),
        )
        cases.same(
            "S-FACTS-047-3",
            "the old block stays",
            found=lambda: numbers(store) == before(rows),
            expected=True,
        )
        product.write(PROJECTION, original)
        changed(product, "b.value < 25")
        lot, listed = write(store, many(30))
        cases.same(
            "S-FACTS-047-3",
            "25 values",
            found=lambda: (
                [block["error"] for block in lot["rejected_blocks"]],
                len(compared(listed)),
                compared(listed)[0],
            ),
            expected=(
                ["stopped: 25 differences, 20 shown"],
                20,
                "difference: sample:sample:many|PL|{} 1990-01-01: 0 before, 1 after",
            ),
        )
    lost = observation("s", geography_key="_X", geography_source_code="PLX99", value=0.25)
    cases.same(
        "S-FACTS-047-3",
        "a value that is gone, one that nobody published, one of an area without a match",
        found=lambda: compare(
            [observation("s"), lost], ("s:sample:value|_X:PLX99|{}", 0.25), ("s:sample:value|DE|{}", 1234567.5)
        ),
        expected=[
            "s:sample:value|DE|{} 2025-01-01: nothing before, 1234567.5 after",
            "s:sample:value|PL|{} 2025-01-01: 1 before, nothing after",
        ],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
