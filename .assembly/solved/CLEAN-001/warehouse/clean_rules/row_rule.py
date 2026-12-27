"""One row per key and no empty key in a clean table (CLEAN-001).

The key of a table of dbt is the text of its test `unique` in warehouse/models/silver/**/*.yml, of its first one without
a condition `where`; the tests of the table stand before those of its columns. The columns are the names in that text,
in their order and once each, without the words of SQL (cast, as, date, varchar, coalesce, concat_ws, row) and without
what stands in quotes. A column inside coalesce(...) may be empty. When every test `unique` has a `where`, the first
one counts, and only the rows that meet its condition are looked at.
Tables that are built file by file have no such test. Their loaders look for double rows themselves; for those in KEYS
this rule asks too.
ROOT is read at every call, so a proof can name another folder; the descriptions of one folder are read once, because a
load asks for thousands of parts.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path
import re
from typing import Any, NamedTuple

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]
# in the form of a test `unique`; the columns are those of SILVER_KEY in ingestion/to_bronze/gus_dbw/entities.py
KEYS = {
    "silver.dbw_observations": "concat_ws('|', entity_id, indicator_id, section_id, period_id, presentation_id, year, "
    + ", ".join(f"coalesce({part}_{n}_id, 0)" for n in range(1, 10) for part in ("dimension", "position"))
    + ")"
}

SILVER = "warehouse/models/silver"
WORDS = frozenset({"cast", "as", "date", "varchar", "coalesce", "concat_ws", "row"})
TOKENS = re.compile(r"'(?:[^']|'')*'|[A-Za-z_]\w*|[()]")


class Key(NamedTuple):
    """What a test `unique` says: the columns, those that may be empty, and the condition for the rows."""

    columns: list[str]
    may_be_empty: list[str]
    where: str = ""


NONE = Key([], [])


def key(table: str, root: Path | None = None) -> list[str]:
    """The columns of the key of the table "silver.x"; empty when it has none."""
    return _key(table, root).columns


def may_be_empty(table: str, root: Path | None = None) -> list[str]:
    """The columns of the key that stand inside coalesce(...)."""
    return _key(table, root).may_be_empty


def faults(new: Path, columns: list[str], optional: list[str] | None = None) -> list[str]:
    """The faults of a Parquet file. "empty area: 3 rows" for each column of the key without `optional`, in their order;
    "double: PL, 2024" for each key that is there twice, in the order of the keys; of more than three double keys the
    first three and "double: 5 keys in all". A key with an empty column is no double key, unless it may be empty."""
    return _faults(new, Key(columns, optional or []))


def check_pull_request(root: Path) -> list[str]:
    """ "silver.x: no test unique" for every table under `models` in warehouse/models/silver/**/*.yml and every file
    warehouse/models/silver/**/*.sql without a test `unique`. No table is exempt and there is no list of such tables."""
    keys = _described(root)
    tables = set(keys) | {f"silver.{path.stem}" for path in (root / SILVER).rglob("*.sql")}
    return [f"{table}: no test unique" for table in sorted(tables) if not keys.get(table, NONE).columns]


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes", or "no: " and the faults joined by "; "; "yes" for a table outside silver and for one without a key."""
    found = _key(table)
    reasons = _faults(new, found) if found.columns else []
    return f"no: {'; '.join(reasons)}" if reasons else "yes"


def _key(table: str, root: Path | None = None) -> Key:
    if not table.startswith("silver."):
        return NONE
    if table in KEYS:
        return _read(KEYS[table])
    return _descriptions(root or ROOT).get(table, NONE)


@cache
def _descriptions(root: Path) -> dict[str, Key]:
    """The keys of one folder, read once."""
    return _described(root)


def _described(root: Path) -> dict[str, Key]:
    """The key of every table that a description file of silver names."""
    found = {}
    for path in sorted((root / SILVER).rglob("*.yml")):
        for model in (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("models") or []:
            tests = _unique_tests(model)
            text, where = next((test for test in tests if not test[1]), tests[0] if tests else ("", ""))
            found[f"silver.{model['name']}"] = _read(text, where)
    return found


def _unique_tests(model: dict[str, Any]) -> list[tuple[str, str]]:
    """Text and condition of each test `unique`: those of the table, then those of its columns."""
    found = []
    for owner in (model, *(model.get("columns") or [])):
        for test in [*(owner.get("tests") or []), *(owner.get("data_tests") or [])]:
            if test == "unique":
                found.append((owner["name"], ""))
            elif isinstance(test, dict) and "unique" in test:
                given = test["unique"] or {}
                text = (given.get("arguments") or given).get("column_name") or owner["name"]
                found.append((text, (given.get("config") or {}).get("where") or ""))
    return found


def _read(text: str, where: str = "") -> Key:
    """The columns in the text of a test."""
    columns: dict[str, bool] = {}
    depth, inside, last = 0, 0, ""
    for token in TOKENS.findall(text):
        if token == "(":
            depth += 1
            inside = inside or (depth if last == "coalesce" else 0)
        elif token == ")":
            inside = 0 if inside == depth else inside
            depth -= 1
        elif token[0] != "'" and token.lower() not in WORDS:
            columns[token] = columns.get(token, False) or inside > 0
        last = token.lower()
    return Key(list(columns), [name for name, optional in columns.items() if optional], where)


def _faults(new: Path, key: Key) -> list[str]:
    """The faults of a Parquet file in the words of this rule."""
    needed = [name for name in key.columns if name not in key.may_be_empty]
    full = " and ".join(f"{name} is not null" for name in needed) or "true"
    shown = " || ', ' || ".join(f"coalesce(cast({name} as varchar), '')" for name in key.columns)
    names = ", ".join(key.columns)
    with duckdb.connect() as db:
        db.read_parquet(str(new)).filter(key.where or "true").create_view("rows")
        found = [(name, _one(db, f"select count(*) from rows where {name} is null")) for name in needed]
        reasons = [f"empty {name}: {count} rows" for name, count in found if count]
        double = db.execute(
            f"select {shown}, count(*) over () from rows where {full} group by {names} having count(*) > 1 "
            f"order by {names} limit 3"
        ).fetchall()
    reasons += [f"double: {text}" for text, _ in double]
    if double and double[0][1] > len(double):
        reasons.append(f"double: {double[0][1]} keys in all")
    return reasons


def _one(db: duckdb.DuckDBPyConnection, query: str) -> int:
    """The number that a query answers."""
    return int(db.execute(query).fetchall()[0][0])
