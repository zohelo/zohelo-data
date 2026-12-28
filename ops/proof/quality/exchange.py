"""Scenario check of QUAL-001: new values are checked before they replace old ones.

Written by the architect before the code. warehouse/quality/exchange.py holds

    FEWER_ROWS_LIMIT = 10       percent; more rows missing than this stops the exchange
    REASONS: dict[str, str]     gold_block to the reason the publisher gave for fewer rows; empty today

    compare(old: Path | None, new: Path, ranges: dict[str, tuple[float, float]], reason: str = "") -> str
        old, new: Parquet files with the columns of a fact (at least series_key, date_key, measure_key, value,
        unit_key, gold_block); old is None when there is no last version. ranges: measure_key to the smallest and the
        largest possible value, both allowed; a measure without a range is not judged by it, nor is an empty value.
        Answers "yes" or "no: " and every fault, joined by "; ", in this order:
            1 key twice                                     series_key and date_key; "2 keys twice"
            1 value outside 0 to 100                        one text per range; "3 values outside ..."; 0.5 stays 0.5
            unit changed                                    a series of both versions has another unit_key
            40 percent fewer rows, the limit is 10          rounded to whole percents, but never down to the limit;
                                                            left out when a reason is given
        The files may hold millions of rows: count with DuckDB, do not read them into Python.
    ranges(measures: dict[str, str], root: Path = ROOT) -> dict[str, tuple[float, float]]
        measures: measure_key to the unit_key of its values. A range is written for a KPI, in
        warehouse/macros/value_range/<source_system>.sql as ['<kpi>', '<pattern>', '<smallest>', '<largest>'] with
        numbers as "5e7". It holds for a measure when a row of the list kpi_measure (warehouse/seed_rows.py) has this
        KPI and source and a measure_key_pattern that fits, the pattern of the range fits too, and the unit of the
        values is the unit_key of the KPI in the list kpi (another unit would need another range). In a pattern % stands
        for any text and every other sign for itself. When several KPIs give a range, the widest counts.
    check(table: str, new: Path, source: list[Path]) -> str
        The function for the place before_replace (.assembly/agreed/warehouse/build_parts/places.py): "yes" for a table
        that is not gold.fact_<...>. Else it reads the rows of the same gold_block values from the table, through
        ingestion.common.r2.catalog(), and answers what compare says. A table that does not exist has no last version.

It must not be called before_replace: ops/runs/find_rules.py starts every function of that name a second time.
warehouse/quality/steps.yaml: quality.exchange: {run: "warehouse.quality.exchange:check", at: before_replace}
"""

from __future__ import annotations

from datetime import date, timedelta
import importlib
from pathlib import Path
import tempfile
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ops.proof.cases import Cases
from ops.proof.step_line import step_line
from ops.proof.store import Store

PROVES = ["warehouse/quality/exchange.py", "warehouse/quality/steps.yaml"]
RATE = "gus:rate"
FOLDER = Path(tempfile.mkdtemp())
Rows = list[dict[str, Any]]


def rows(count: int, *, unit: str = "pct", value: float = 5.0, block: str = "rule:gus:a") -> Rows:
    """So many values of one block, 100 periods in each series."""
    return [
        {
            "series_key": f"{RATE}|{n // 100}",
            "date_key": date(2000, 1, 1) + timedelta(days=n % 100),
            "measure_key": RATE,
            "value": value,
            "unit_key": unit,
            "gold_block": block,
        }
        for n in range(count)
    ]


def changed(all_rows: Rows, place: int, **values: Any) -> Rows:
    """The same rows with another content in one of them."""
    return [{**row, **values} if n == place else row for n, row in enumerate(all_rows)]


def stored(name: str, content: Rows) -> Path:
    """The rows as a Parquet file."""
    path = FOLDER / f"{name}.parquet"
    pq.write_table(pa.Table.from_pylist(content), path)
    return path


def said(answer: str) -> str:
    """The answer in the words of the issue."""
    return "exchanged" if answer == "yes" else answer.replace("no: ", "not exchanged: ", 1)


def judged(old: Rows | None, new: Rows, *, low: float = 0, high: float = 100, reason: str = "") -> str:
    """What the comparison says about a new version."""
    module = importlib.import_module("warehouse.quality.exchange")
    before = None if old is None else stored("old", old)
    return said(module.compare(before, stored("new", new), {RATE: (low, high)}, reason))


def real_ranges() -> str:
    """Three measures of Eurostat with the ranges of the repository: one KPI, another unit, and no KPI."""
    module = importlib.import_module("warehouse.quality.exchange")
    measures = {
        "eurostat:UNE_RT_A:PC_ACT": "pct_labour_force",
        "eurostat:NAMQ_10_GDP:CLV_PCH_PRE:B1GQ": "index_pp_100",
        "eurostatXUNE_RT_A:PC_ACT": "pct_labour_force",
    }
    return "; ".join(f"{key} {low:g} to {high:g}" for key, (low, high) in module.ranges(measures).items())


def in_the_build(store: Store) -> str:
    """The function of the build: other blocks of the table are no part of the last version, other tables pass."""
    module = importlib.import_module("warehouse.quality.exchange")
    store.put("gold.fact_labour_annual", rows(1000) + rows(5000, block="rule:gus:b"))
    fewer = stored("fewer", rows(600))
    answers = [
        module.check("gold.fact_labour_annual", fewer, []),
        module.check("gold.fact_labour_annual", stored("same", rows(950)), []),
        module.check("gold.fact_labour_monthly", fewer, []),
        module.check("silver.x", stored("other", [{"a": 1}]), []),
    ]
    return " | ".join(said(answer) for answer in answers)


def main() -> int:
    """All scenarios of QUAL-001."""
    cases = Cases()
    full = rows(10_000)
    wrong = "not exchanged: 1 value outside 0 to 100"
    cases.same(
        "S-QUAL-001-1", "140, range 0 to 100", found=lambda: judged(full, changed(full, 7, value=140.0)), expected=wrong
    )
    cases.same(
        "S-QUAL-001-1",
        "two values in the first version of all, one below and one above",
        found=lambda: judged(None, changed(changed(full, 7, value=30.6), 8, value=-0.1), low=0, high=30.5),
        expected="not exchanged: 2 values outside 0 to 30.5",
    )
    cases.same(
        "S-QUAL-001-1",
        "0, 100 and an empty value are possible",
        found=lambda: judged(full, changed(changed(changed(full, 1, value=0.0), 2, value=100.0), 3, value=None)),
        expected="exchanged",
    )
    cases.same(
        "S-QUAL-001-1",
        "the ranges of the repository",
        found=real_ranges,
        expected="eurostat:UNE_RT_A:PC_ACT 0 to 60",
    )
    cases.same(
        "S-QUAL-001-2",
        "10,000 then 6,000 rows",
        found=lambda: judged(full, rows(6000)),
        expected="not exchanged: 40 percent fewer rows, the limit is 10",
    )
    cases.same("S-QUAL-001-2", "10 percent", found=lambda: judged(full, rows(9000)), expected="exchanged")
    cases.same(
        "S-QUAL-001-2",
        "a little more than 10 percent",
        found=lambda: judged(full, rows(8990)),
        expected="not exchanged: 11 percent fewer rows, the limit is 10",
    )
    cases.same(
        "S-QUAL-001-2",
        "with a reason of the publisher",
        found=lambda: judged(full, rows(6000), reason="the series ended"),
        expected="exchanged",
    )
    cases.same(
        "S-QUAL-001-3",
        "thousand persons then persons",
        found=lambda: judged(rows(200, unit="ths_persons"), rows(200, unit="persons")),
        expected="not exchanged: unit changed",
    )
    cases.same(
        "S-QUAL-001-3",
        "a new series with another unit",
        found=lambda: judged(rows(200), rows(200) + changed(rows(201), 200, unit_key="persons")[200:]),
        expected="exchanged",
    )
    cases.same(
        "S-QUAL-001-4", "10,000 then 10,120 rows", found=lambda: judged(full, rows(10_120)), expected="exchanged"
    )
    cases.same(
        "S-QUAL-001-4",
        "one key twice, and every other fault named after it",
        found=lambda: judged(rows(1000), [*rows(500, unit="persons", value=101.0), *rows(1)]),
        expected="not exchanged: 1 key twice; 500 values outside 0 to 100; unit changed; "
        "50 percent fewer rows, the limit is 10",
    )
    cases.same(
        "S-QUAL-001-4",
        "the build asks",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.exchange"),
        expected="warehouse.quality.exchange:check, at: before_replace",
    )
    with Store() as store:
        cases.same(
            "S-QUAL-001-4",
            "only the same block of the same table is compared",
            found=lambda: in_the_build(store),
            expected="not exchanged: 40 percent fewer rows, the limit is 10 | exchanged | exchanged | exchanged",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
