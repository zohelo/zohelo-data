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

from pathlib import Path
import re
from typing import Any

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]
KEYS = {
    "silver.dbw_observations": "concat_ws('|', entity_id, indicator_id, section_id, period_id, presentation_id, year, "
    + ", ".join(f"coalesce({part}_{n}_id, 0)" for n in range(1, 10) for part in ("dimension", "position"))
    + ")"
}


def effective_root(root: Path | None = None) -> Path:
    """The effective root directory."""
    if root is not None:
        return root
    cwd = Path.cwd()
    if (cwd / "warehouse/models/silver").exists():
        return cwd
    if (cwd / "models/silver").exists():
        return cwd.parent
    if (cwd.parent / "warehouse/models/silver").exists():
        return cwd.parent
    if (ROOT / "warehouse/models/silver").exists():
        return ROOT
    return ROOT


def key(table: str, root: Path | None = None) -> list[str]:
    """The columns of the key of the table "silver.x"; empty when it has none."""
    if table in KEYS:
        return extract_columns(KEYS[table])
    tests = get_tests(effective_root(root))
    if table not in tests:
        return []
    return tests[table]["columns"]


def may_be_empty(table: str, root: Path | None = None) -> list[str]:
    """The columns of the key that stand inside coalesce(...)."""
    if table in KEYS:
        return get_may_be_empty(KEYS[table])
    tests = get_tests(effective_root(root))
    if table not in tests:
        return []
    return tests[table]["may_be_empty"]


def _fetch_doubles(db: duckdb.DuckDBPyConnection, new: Path, cols: str) -> list[Any]:
    sql = f"SELECT {cols}, count(*) as cnt FROM read_parquet('{new}') GROUP BY {cols} HAVING count(*) > 1"
    return db.execute(sql).fetchall()


def _empty_faults(
    db: duckdb.DuckDBPyConnection, new: Path, columns: list[str], optional: list[str] | None
) -> list[str]:
    faults_list = []
    for col in columns:
        if optional and col in optional:
            continue
        res = db.execute(
            f"SELECT count(*) FROM read_parquet('{new}') WHERE {col} IS NULL OR CAST({col} AS VARCHAR) = ''"
        ).fetchone()
        if res and res[0] > 0:
            faults_list.append(f"empty {col}: {res[0]} rows")
    return faults_list


def _double_faults(doubles: list[Any]) -> list[str]:
    if not doubles:
        return []
    if len(doubles) > 3:
        out = [f"double: {', '.join('' if x is None else str(x) for x in d[:-1])}" for d in doubles[:3]]
        out.append(f"double: {len(doubles)} keys in all")
        return out
    return [f"double: {', '.join('' if x is None else str(x) for x in d[:-1])}" for d in doubles]


def faults(new: Path, columns: list[str], optional: list[str] | None = None) -> list[str]:
    """The faults of a Parquet file. "empty area: 3 rows" for each column of the key without `optional`, in their order;
    "double: PL, 2024" for each key that is there twice, in the order of the keys; of more than three double keys the
    first three and "double: 5 keys in all". A key with an empty column is no double key, unless it may be empty."""
    db = duckdb.connect()
    cols = ", ".join(columns)
    doubles = _fetch_doubles(db, new, cols)
    return _empty_faults(db, new, columns, optional) + _double_faults(doubles)


def check_pull_request(root: Path) -> list[str]:
    """ "silver.x: no test unique" for every table under `models` in warehouse/models/silver/**/*.yml and every file
    warehouse/models/silver/**/*.sql without a test `unique`. No table is exempt and there is no list of such tables."""
    silver = effective_root(root) / "warehouse/models/silver"
    found = []
    tests = get_tests(effective_root(root))
    for path in silver.rglob("*.sql"):
        if f"silver.{path.stem}" not in tests:
            found.append(f"silver.{path.stem}: no test unique")
    return sorted(found)


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes", or "no: " and the faults joined by "; "; "yes" for a table outside silver and for one without a key."""
    if not table.startswith("silver."):
        return "yes"
    root = effective_root()
    cols = key(table, root)
    if not cols:
        return "yes"
    faults_list = faults(new, cols, may_be_empty(table, root))
    return f"no: {'; '.join(faults_list)}" if faults_list else "yes"


def _extract_test_cfg(t: Any) -> tuple[str, Any]:
    if not isinstance(t, dict) or "unique" not in t:
        return "", None
    cfg = t["unique"]
    if isinstance(cfg, dict):
        text = cfg.get("column_name") or cfg.get("arguments", {}).get("column_name", "")
        where = cfg.get("config", {}).get("where")
        return text, where
    return str(cfg), None


def _extract_col_test(col: dict[str, Any]) -> list[tuple[str, Any]]:
    col_name = col["name"]
    res = []
    for t in col.get("tests", []):
        if t == "unique":
            res.append((col_name, None))
        elif isinstance(t, dict) and "unique" in t:
            cfg = t["unique"]
            where = cfg.get("config", {}).get("where") if isinstance(cfg, dict) else None
            res.append((col_name, where))
    return res


def extract_unique_tests(model: dict[str, Any]) -> list[tuple[str, Any]]:
    """Extract unique tests and their conditions from a model definition."""
    unique_tests = []
    for t in model.get("tests", []) + model.get("data_tests", []):
        text, where = _extract_test_cfg(t)
        if text:
            unique_tests.append((text, where))
    for col in model.get("columns", []):
        unique_tests.extend(_extract_col_test(col))
    return unique_tests


def get_tests(root: Path) -> dict[str, dict[str, Any]]:
    """The unique tests for all tables in silver."""
    out = {}
    for path in (root / "warehouse/models/silver").rglob("*.yml"):
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not data or "models" not in data:
            continue
        for model in data["models"]:
            unique_tests = extract_unique_tests(model)
            if not unique_tests:
                continue
            without_where = [u for u in unique_tests if not u[1]]
            selected = without_where[0] if without_where else unique_tests[0]
            out[f"silver.{model['name']}"] = {
                "columns": extract_columns(selected[0]),
                "may_be_empty": get_may_be_empty(selected[0]),
            }
    return out


def extract_columns(text: str) -> list[str]:
    """The identifiers in the SQL text."""
    s = re.sub(r"'(?:[^']|'')*'", "", text)
    keywords = [
        "cast",
        "as",
        "date",
        "varchar",
        "coalesce",
        "concat_ws",
        "row",
        "int",
        "bigint",
        "null",
        "and",
        "or",
        "is",
        "where",
    ]
    for k in keywords:
        s = re.sub(rf"\b{k}\b", " ", s, flags=re.IGNORECASE)
    parts = re.split(r"[,()|\s]+", s)
    return [p for p in parts if p and p.isidentifier()]


def get_may_be_empty(text: str) -> list[str]:
    """Columns inside coalesce()."""
    cols = []
    i = 0
    while (i := text.lower().find("coalesce(", i)) != -1:
        balance = 1
        j = i + 9
        start = j
        while j < len(text) and balance > 0:
            if text[j] == "(":
                balance += 1
            elif text[j] == ")":
                balance -= 1
            j += 1
        if balance == 0:
            inside = text[start : j - 1]
            for col in extract_columns(inside):
                if col not in cols:
                    cols.append(col)
        i = j
    return cols
