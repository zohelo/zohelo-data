"""Checks a new version of a table against the last one before it replaces it.

A version that fails stays out: the old one is kept and the reasons are the answer.
"""

from __future__ import annotations

import csv
from pathlib import Path
import re
import tempfile
from typing import Any

import duckdb
import pyarrow.parquet as pq
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.expressions import In

from ingestion.common.r2 import catalog

ROOT = Path(__file__).resolve().parents[2]
FEWER_ROWS_LIMIT = 10
REASONS: dict[str, str] = {}
FIELD = r"""\s*['"]?([^'"\],]*?)['"]?\s*"""
RANGE = re.compile(r"\[" + ",".join([FIELD] * 4) + r"\]")


def compare(old: Path | None, new: Path, ranges: dict[str, tuple[float, float]], reason: str = "") -> str:
    """The answer for a new version: yes, or no with every fault joined by "; "."""
    errors = _key_fault(new) + _range_faults(new, ranges)
    if old is not None:
        errors += _unit_fault(old, new) + _rows_fault(old, new, reason)
    return "yes" if not errors else "no: " + "; ".join(errors)


def check(table: str, new: Path, source: list[Path]) -> str:
    """The answer for a new version of a table of the build; tables that are no fact pass."""
    if not table.startswith("gold.fact_"):
        return "yes"
    blocks = _blocks(new)
    reason = "; ".join(REASONS[block] for block in blocks if block in REASONS)
    with tempfile.TemporaryDirectory() as folder:
        old = _last_version(table, blocks, Path(folder) / "old.parquet")
        return compare(old, new, ranges(_measures(new)), reason)


def ranges(measures: dict[str, str], root: Path = ROOT) -> dict[str, tuple[float, float]]:
    """The range of each measure that a KPI of its source gives; the widest one when several do."""
    kpi_units = {row["kpi_key"]: row["unit_key"] for row in _seed("kpi", root)}
    links = _seed("kpi_measure", root)
    found: dict[str, tuple[float, float]] = {}
    for key, unit in measures.items():
        source = key.split(":", 1)[0]
        fitting = [entry for entry in _macro_ranges(source, root) if _holds(entry, key, unit, kpi_units, links)]
        if fitting:
            found[key] = (min(entry[2] for entry in fitting), max(entry[3] for entry in fitting))
    return found


def _holds(
    entry: tuple[str, str, float, float],
    key: str,
    unit: str,
    kpi_units: dict[str, str],
    links: list[dict[str, str]],
) -> bool:
    """Whether a range of a KPI holds for a measure with this unit."""
    kpi, pattern, _, _ = entry
    source = key.split(":", 1)[0]
    linked = any(
        row["kpi_key"] == kpi and row["source_system"] == source and _fits(row["measure_key_pattern"], key)
        for row in links
    )
    return kpi_units.get(kpi) == unit and linked and _fits(pattern, key)


def _macro_ranges(source: str, root: Path) -> list[tuple[str, str, float, float]]:
    """The ranges written in the macro of the source: KPI, pattern, smallest and largest value."""
    path = root / "warehouse" / "macros" / "value_range" / f"{source}.sql"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    return [(kpi, pattern, float(low), float(high)) for kpi, pattern, low, high in RANGE.findall(text)]


def _fits(pattern: str, text: str) -> bool:
    """Whether the text fits the pattern, where % stands for any text and every other sign for itself."""
    regex = ".*".join(re.escape(part) for part in pattern.split("%"))
    return re.fullmatch(regex, text, re.DOTALL) is not None


def _seed(folder: str, root: Path) -> list[dict[str, str]]:
    """The rows of one seed list in warehouse/seed_rows."""
    rows: list[dict[str, str]] = []
    for path in sorted((root / "warehouse" / "seed_rows" / folder).glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            rows.extend(csv.DictReader(handle))
    return rows


def _last_version(table: str, blocks: list[str], target: Path) -> Path | None:
    """The rows of the blocks in the last version of the table, written to target; None when there is none."""
    try:
        found = catalog().load_table(table)
    except NoSuchTableError:
        return None
    pq.write_table(found.scan(row_filter=In("gold_block", blocks)).to_arrow(), target)
    return target


def _file(path: Path) -> str:
    """The SQL that reads a Parquet file."""
    return "read_parquet('" + path.as_posix().replace("'", "''") + "')"


def _query(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    """The rows that DuckDB gives for a query."""
    with duckdb.connect() as db:
        return db.execute(sql, params).fetchall()


def _scalar(sql: str, params: list[Any] | None = None) -> Any:
    """The first value of the first row that DuckDB gives for a query."""
    return _query(sql, params)[0][0]


def _measures(new: Path) -> dict[str, str]:
    """The unit of each measure in a new version."""
    return {key: unit for key, unit in _query(f"select distinct measure_key, unit_key from {_file(new)}")}


def _blocks(new: Path) -> list[str]:
    """The gold blocks in a new version."""
    return [row[0] for row in _query(f"select distinct gold_block from {_file(new)} order by gold_block")]


def _key_fault(new: Path) -> list[str]:
    """A text when keys of series and date stand more than once."""
    sql = f"select count(*) from (select series_key, date_key from {_file(new)} group by all having count(*) > 1)"
    twice = _scalar(sql)
    if not twice:
        return []
    return [f"{twice} key twice" if twice == 1 else f"{twice} keys twice"]


def _range_faults(new: Path, ranges: dict[str, tuple[float, float]]) -> list[str]:
    """One text for each range that values of the new version leave."""
    texts: list[str] = []
    sql = f"select count(*) from {_file(new)} where measure_key = ? and value is not null and (value < ? or value > ?)"
    for measure, (low, high) in ranges.items():
        count = _scalar(sql, [measure, low, high])
        if count:
            word = "value" if count == 1 else "values"
            texts.append(f"{count} {word} outside {low:g} to {high:g}")
    return texts


def _unit_fault(old: Path, new: Path) -> list[str]:
    """A text when a series of both versions has another unit."""
    changed = _scalar(
        f"select count(*) from (select distinct series_key, unit_key from {_file(old)}) as o "
        f"join (select distinct series_key, unit_key from {_file(new)}) as n using (series_key) "
        "where o.unit_key <> n.unit_key"
    )
    return ["unit changed"] if changed else []


def _rows_fault(old: Path, new: Path, reason: str) -> list[str]:
    """A text when the new version has more than the limit of rows fewer, unless the publisher gave a reason."""
    if reason:
        return []
    before = _scalar(f"select count(*) from {_file(old)}")
    after = _scalar(f"select count(*) from {_file(new)}")
    if not before or after >= before or (before - after) * 100 <= FEWER_ROWS_LIMIT * before:
        return []
    shown = max(round((before - after) * 100 / before), FEWER_ROWS_LIMIT + 1)
    return [f"{shown} percent fewer rows, the limit is {FEWER_ROWS_LIMIT}"]
