"""What the checks of FACTS-005 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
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
    SOURCE,
    Value,
    in_gold,
    program,
    summary,
)
from ops.proof.filled import fill
from ops.proof.observations import observation, put_observations
from ops.proof.product import key
from ops.proof.store import Store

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
