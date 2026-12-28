"""Scenario check of FACTS-004: every series is in Gold, or a written reason says why not.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/observations_parts/left_out.py.

- warehouse/observations_parts/left_out.yaml is the only list of reasons. It starts as an empty list `[]` when no
  reason is known; the list of KPIs has no say in what is written.
- work() asks left_out.py right after the build step, before anything else is made of the rows:
  first take_out() leaves out the series that a reason names, from all tables of the block, then wrong_period() looks at
  the rows that stay. The key of a series is the one of Gold (measure | area | breakdown, warehouse/macros/
  poc_blocks.sql poc_series_key).
- A block of which nothing stays is an excluded block, as one without a period today: "excluded: <reason>".
- A value in a year that gold.dim_calendar does not have (before 1900 or after 2100) refuses the whole block:
  "rejected_blocks" holds "period 9999: 1 value", and its last good version stays. A period for which a build step finds
  no date at all is counted under "not_loaded" as today.
- The summary gets "left_out": {"text": 12}, the series of the blocks that were written; {} without any.
- In warehouse/macros/poc_blocks.sql nothing decides by the list of KPIs which values Gold holds. poc_observations()
  must stay free of it. poc_concepts() only names what a measure means, leaves nothing out and stays as it is.
"""

from __future__ import annotations

from datetime import date
import importlib
from pathlib import Path
import re
import tempfile
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ops.proof.blocks import BLOCK, SOURCE, Value, in_gold, load, put_places, reasons
from ops.proof.cases import Cases
from ops.proof.product import Product
from ops.proof.store import ROOT, Store

PROVES = [
    "warehouse/observations.py",
    "warehouse/observations_parts/work.py",
    "warehouse/observations_parts/commit.py",
    "warehouse/observations_parts/left_out.py",
    "warehouse/observations_parts/left_out.yaml",
    "warehouse/macros/poc_blocks.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
LIST = "warehouse/observations_parts/left_out.yaml"
COUNTIES = {f"POWIAT {n:03}": f"TERC:{1000 + n}" for n in range(1, 381)}
TWELVE = list(COUNTIES)[:12]
REASON = f"""- reason: "text, not a number"
  source: {SOURCE}
  series: ['{SOURCE}:{BLOCK}:*|*|*"77":"9002"*']
- reason: "secret, the publisher asks for it"
  source: {SOURCE}
  series: ["{SOURCE}:9999_1_1_1:*"]
"""


def areas(store: Store) -> str:
    """The number of areas in Gold, each with its value."""
    return f"{len({row['geography_key'] for row in in_gold(store, 'geography_key', 'value')})} areas in Gold"


def version(store: Store) -> str:
    """Whether all 380 values are those of 2024."""
    years = [row["date_key"].year for row in in_gold(store, "date_key")]
    return "last good version" if years == [2024] * 380 else "another version"


def taken_out(done: dict[str, Any]) -> str:
    """What the report says about series left out."""
    return "; ".join(f"left out: {number}, {word}" for word, number in done["left_out"].items())


def groups(store: Store, table: str) -> list[str]:
    """The groups of the series in a table of the block, each once with the number of its series."""
    keys = {row["series_key"] for row in store.rows(table, "series_key")}
    found = [re.findall(r'"77":"(\d+)"', key)[0] for key in keys]
    return [f"{group}: {found.count(group)}" for group in sorted(set(found))]


def wrong(*days: date) -> str:
    """What the check of periods says about a build with values on these days."""
    program = importlib.import_module("warehouse.observations_parts.left_out")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "build.parquet"
        columns = {"date_key": pa.array(days, pa.date32()), "period_label": [str(day.year) for day in days]}
        pq.write_table(pa.table(columns), path)
        return str(program.wrong_period(path))


def matches(word: str) -> str:
    """How often the word stands in what decides which series are in Gold."""
    macro = (ROOT / "warehouse/macros/poc_blocks.sql").read_text(encoding="utf-8")
    body = macro.split("{% macro poc_observations(")[1].split("{% endmacro %}")[0]
    program = (ROOT / "warehouse/observations_parts/left_out.py").read_text(encoding="utf-8")
    named = (ROOT / LIST).read_text(encoding="utf-8")
    return f"{sum(text.lower().count(word) for text in (body, program, named))} matches"


def main() -> int:
    """All scenarios of FACTS-004."""
    cases = Cases()
    counties = [Value(name, 2024, str(n)) for n, name in enumerate(COUNTIES, 1)]
    # The new version keeps all 380 numbers: with fewer rows the rule of QUAL-001 would refuse the block (10 percent).
    numbers = [Value(name, 2024, "5", "liczba") for name in COUNTIES]
    both = [*numbers, *(Value(name, 2024, "5", "opis") for name in TWELVE)]
    with Store() as store, Product() as product:
        put_places(store, COUNTIES)
        product.write(LIST, "[]\n")
        done = load(store, counties)
        cases.same("S-FACTS-004-1", "series X, 380 counties", found=lambda: areas(store), expected="380 areas in Gold")
        cases.same("S-FACTS-004-1", "nothing is left out", found=lambda: done["left_out"], expected={})

        wrong_year = [*counties[:-1], counties[-1]._replace(year=9999)]
        stopped = load(store, wrong_year, version=2)
        cases.same(
            "S-FACTS-004-3",
            "period 9999",
            found=lambda: f'{version(store)}, "{reasons(stopped)[0].split(":")[0]}"',
            expected='last good version, "period 9999"',
        )
        cases.same(
            "S-FACTS-004-3",
            "the words of the report",
            found=lambda: reasons(stopped),
            expected=["period 9999: 1 value"],
        )

        product.write(LIST, REASON)
        done_both = load(store, both, version=3)
        cases.same("S-FACTS-004-2", "12 series", found=lambda: taken_out(done_both), expected="left out: 12, text")
        cases.same(
            "S-FACTS-004-2",
            "the other 380 are in Gold, and no table of the block knows those left out",
            found=lambda: (groups(store, "gold.fact_population_annual"), groups(store, f"gold.{SOURCE}_series")),
            expected=(["9001: 380"], ["9001: 380"]),
        )
        only_text = [value._replace(group="opis") for value in numbers[:12]]
        product.write(LIST, REASON.replace("9002", "9001"))
        nothing = load(store, only_text, version=4)
        cases.same(
            "S-FACTS-004-2",
            "a block of which nothing stays",
            found=lambda: (nothing["blocks_excluded"], reasons(nothing), nothing["rejected"]),
            expected=(1, ["excluded: text, not a number"], 0),
        )
    first, last = date(1900, 1, 1), date(2100, 12, 31)
    cases.same("S-FACTS-004-3", "1900 and 2100 are in the calendar", found=lambda: wrong(first, last), expected="")
    cases.same(
        "S-FACTS-004-3",
        "1899 once and 2101 twice",
        found=lambda: wrong(first, date(2101, 1, 1), date(1899, 12, 31), date(2101, 6, 1)),
        expected="period 1899: 1 value; period 2101: 2 values",
    )
    cases.same("S-FACTS-004-4", 'search "kpi"', found=lambda: matches("kpi"), expected="0 matches")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
