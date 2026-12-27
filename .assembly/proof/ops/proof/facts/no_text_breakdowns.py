"""Scenario check of FACTS-008: no table of facts holds a breakdown as text, and every number is still the same.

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

import csv
from datetime import date
import importlib
import io
from pathlib import Path
import re
import tempfile
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ops.proof.blocks import FACT, in_gold, program, summary
from ops.proof.cases import Cases
from ops.proof.filled import fill
from ops.proof.observations import HOLDER, observation, put_observations
from ops.proof.product import Product, key
from ops.proof.store import Store, sample

PROVES = ["warehouse/facts.py", "warehouse/facts_parts/write.py", "warehouse/macros/poc_breakdown.sql"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
INDICATOR = "measure_key, indicator_sk long, source_sk long, subject_area, source_system, feed, is_special flag"
PROJECTION = "warehouse/entity/gold_observations.sql"
AGE = '{"age":"Y15-24"}'


def published() -> list[dict[str, Any]]:
    """The values of the sample files, as a build step gives them, and one with a breakdown by age."""
    text = sample("gus_dbw", "1013_396_93_4_pl.csv").decode("utf-8")
    rows = [
        observation(
            "sample",
            geography_key=f"TERC:{line['id_pozycja_1']}",
            date_key=date(int(line["id_daty"]), 1, 1),
            value=float(line["wartosc"].replace(",", ".")),
        )
        for line in csv.DictReader(io.StringIO(text), delimiter=";")
    ]
    rates = sample("nbp_interest_rates", "rates_archive.xml").decode("utf-8")
    for start, table in re.findall(r'obowiazuje_od="([\d-]+)">(.*?)</pozycje>', rates, re.DOTALL):
        for name, rate in re.findall(r'<pozycja id="(\w+)"[^>]*oprocentowanie="([\d,]+)"', table):
            number = float(rate.replace(",", "."))
            rows.append(
                observation("sample", measure=name, frequency="D", date_key=date.fromisoformat(start), value=number)
            )
    return [*rows, observation("sample", measure="young", breakdown_json=AGE, value=12.5)]


def many(number: int) -> list[dict[str, Any]]:
    """A block with this many values, one for each year."""
    return [observation("sample", measure="many", date_key=date(1990 + n, 1, 1), value=float(n)) for n in range(number)]


def write(store: Store, rows: list[dict[str, Any]]) -> tuple[dict[str, Any], str]:
    """Writes the rows as one curated block; the summary, and what the program printed."""
    put_observations(store, rows)
    keys = sorted({row["measure_key"] for row in rows})
    about = {"source_sk": 2, "subject_area": "population", "source_system": "sample", "feed": "curated"}
    listed = [{"measure_key": name, "indicator_sk": n, "is_special": False, **about} for n, name in enumerate(keys, 1)]
    fill(store, "gold.dim_indicator", INDICATOR, listed)
    printed = program(store, "platform", "gold.facts")
    return summary(printed, "curated-gold-facts"), printed


def numbers(store: Store) -> list[tuple[str, str, date, float]]:
    """Measure, area, day and number of all facts of the block, in both of its tables."""
    names = ("measure_key", "geography_key", "date_key", "value")
    daily = "gold.fact_population_daily"
    rows = [*in_gold(store, *names), *(store.rows(daily, *names) if store.exists(daily) else [])]
    return sorted((row["measure_key"], row["geography_key"], row["date_key"], row["value"]) for row in rows)


def before(rows: list[dict[str, Any]]) -> list[tuple[str, str, date, float]]:
    """The same of the rows of the build step."""
    return sorted((row["measure_key"], row["geography_key"], row["date_key"], row["value"]) for row in rows)


def breakdown(store: Store) -> tuple[str, list[str]]:
    """How the breakdown by age stands in the facts, and the columns that hold a breakdown."""
    found = store.rows(FACT)
    young = [row["breakdown_sk"] for row in found if row["measure_key"].endswith(":young")]
    wanted = [key("breakdown", "sample", "sample:sample", "age=Y15-24")]
    text = "no breakdown_json" if not any(name.endswith("_json") for name in found[0]) else "breakdown_json"
    return f"breakdown_sk {'set' if young == wanted else young}, {text}", [n for n in found[0] if "breakdown" in n]


def compared(printed: str) -> list[str]:
    """What the program says about the comparison."""
    return re.findall(rf"^(?:difference: .*|{HOLDER}: .* differences .*)$", printed, re.MULTILINE)


def text_columns(*names: str) -> Any:
    """The columns that would hold a breakdown as text."""
    return importlib.import_module("warehouse.facts_parts.write").text_columns(names)


def compare(build: list[dict[str, Any]], *finished: tuple[str, float]) -> Any:
    """The differences between these rows of a build step and finished rows of 2025, given as series and number."""
    columns = ("measure_key", "geography_key", "geography_source_code", "breakdown_json", "date_key", "value")
    done = [{"series_key": name, "date_key": date(2025, 1, 1), "value": number} for name, number in finished]
    with tempfile.TemporaryDirectory() as folder:
        paths = [Path(folder) / "build.parquet", Path(folder) / "rows.parquet"]
        pq.write_table(pa.Table.from_pylist([{name: row[name] for name in columns} for row in build]), paths[0])
        pq.write_table(pa.Table.from_pylist(done), paths[1])
        program_file = importlib.import_module("warehouse.facts_parts.write")
        return program_file.differences([str(paths[0])], paths[1])


def changed(product: Product, condition: str) -> None:
    """The copy of the product writes the values that meet the condition with 1 more."""
    text = product.read(PROJECTION)
    product.write(PROJECTION, re.sub(r"\n    b\.value,\n", f"\n    b.value + ({condition})::int as value,\n", text))


def main() -> int:
    """All scenarios of FACTS-008."""
    cases = Cases()
    rows = published()
    with Store() as store, Product() as product:
        done, printed = write(store, rows)
        cases.same(
            "S-FACTS-008-1",
            "age 15 to 24",
            found=lambda: breakdown(store),
            expected=("breakdown_sk set, no breakdown_json", ["breakdown_sk"]),
        )
        cases.same(
            "S-FACTS-008-1",
            "a column with a breakdown as text is named",
            found=lambda: text_columns("value", "breakdown_sk", "breakdown_label_json", "breakdown_json", "series_key"),
            expected=["breakdown_label_json", "breakdown_json"],
        )
        cases.same(
            "S-FACTS-008-2",
            "all sample files",
            found=lambda: (compared(printed), done["result"], done["rows_in_facts"]),
            expected=(["poc_build_nbp_prices: 0 differences in 8 values"], "complete", 8),
        )
        cases.same(
            "S-FACTS-008-2",
            "each number is the same",
            found=lambda: numbers(store) == before(rows),
            expected=True,
        )

        original = product.read(PROJECTION)
        changed(product, "b.measure_key like '%:young'")
        stopped, said = write(store, rows)
        cases.same(
            "S-FACTS-008-3",
            "1 value",
            found=lambda: re.sub(r": \d+ differences?", "", stopped["rejected_blocks"][0]["error"]),
            expected="stopped, 1 shown",
        )
        cases.same(
            "S-FACTS-008-3",
            "the words of the report",
            found=lambda: ([block["error"] for block in stopped["rejected_blocks"]], compared(said), stopped["exit"]),
            expected=(
                ["stopped: 1 difference, 1 shown"],
                [f"difference: sample:sample:young|PL|{AGE} 2025-01-01: 12.5 before, 13.5 after"],
                1,
            ),
        )
        cases.same(
            "S-FACTS-008-3",
            "the old block stays",
            found=lambda: numbers(store) == before(rows),
            expected=True,
        )
        product.write(PROJECTION, original)
        changed(product, "b.value < 25")
        lot, listed = write(store, many(30))
        cases.same(
            "S-FACTS-008-3",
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
        "S-FACTS-008-3",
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
