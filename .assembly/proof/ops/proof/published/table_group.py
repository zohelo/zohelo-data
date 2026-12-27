"""Scenario check of PUBL-016: publishing finds its tables by name.

Written by the architect before the code. What is settled here:

- The programs ask warehouse/build_parts/table_group.py, group(name), for the group of every table that they read
  themselves. The lists CATALOG_TABLES and TOPIC_TABLES and the names COVERAGE, GEO_UNITS, GEO_NAMES and RELEASES hold
  the name of the table alone; the pair is made where the table is read. They ask while they run, not when the file is
  loaded.
- The rows of the KPIs come from warehouse/kpi.py as before; "namespace" stays its input, and the pairs under which
  these rows are kept are made with it.
- A run with another namespace than "gold", a trial, reads the tables of CATALOG_TABLES from that group, as before.
"""

from __future__ import annotations

import ast
import itertools
import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc

from ops.proof.cases import Cases
from ops.proof.publishing import Publishing, rules, value
from ops.proof.stand_in import stand_in

PROVES = [
    "warehouse/publish_parts/tables_v1.py",
    "warehouse/publish_parts/files_v1.py",
    "warehouse/publish_parts/files_v2.py",
]
ROOT = Path(__file__).resolve().parents[3]
GROUPS = {"gold", "gold_stage", "meta", "silver"}
SILVER = {"releases", "prg_units"}
OF_KPIS = {"bridge_kpi_measure", "dim_indicator", "dim_series", "dim_breakdown", "dim_breakdown_slot", "dim_measure"}
OF_KPIS |= {"dim_geography", "dim_calendar"}  # warehouse/kpi.py reads these from gold; it is no part of this issue
VALUES = [value("unemployment_rate", "eurostat:UNE_RT_A:PC_ACT", "PL", "2025", 3.1)]


def moved(run: Publishing, name: str, group: str) -> None:
    """Puts a table into another group; the KPIs keep theirs."""
    held = next(key for key in run.tables.held if key.endswith(f".{name}"))
    run.tables.held[f"{group}.{name}"] = run.tables.held[held]
    if held != f"{group}.{name}" and name not in OF_KPIS:
        del run.tables.held[held]


def published(groups: dict[str, str], change: Any = None) -> dict[str, Any]:
    """The files of a run in which these tables stand in these groups, without the times of the run."""

    def group(name: str, project: Path | None = None) -> str:
        return groups.get(name) or ("silver" if name in SILVER else "gold")

    given = {"group": group, "table": lambda name, project=None: f"{group(name)}.{name}"}
    with rules(), stand_in("warehouse.build_parts.table_group", **given), Publishing(VALUES) as run:
        if change:
            change(run)
        for name, place in groups.items():
            moved(run, name, place)
        if ended := run.start():
            return {"ended": ended}
        return {key: still(run, key) for key in run.keys("06_published/")}


def still(run: Publishing, key: str) -> Any:
    """The content without the times of the run."""
    body = run.body(key)
    if key.endswith("json"):
        return without_times(json.loads(body))
    return len(body) if key.endswith("ics") else body


def without_times(held: Any) -> Any:
    """Takes the times of the run out."""
    if isinstance(held, dict):
        times = {"generated_at", "loaded_at", "next_load_at", "made", "sha256", "name"}
        return {name: without_times(part) for name, part in held.items() if name not in times}
    return [without_times(part) for part in held] if isinstance(held, list) else held


def same() -> str:
    """Every table where it is today, against every table in another group."""
    names = ["coverage", "prg_units", "dim_geography", "releases", "topic", "topic_kpi", "topic_rank", "topic_matches"]
    names += ["news_outlet", "release_calendar", "kpi_v2_map", "release_kpi", "kpi", "kpi_measure", "kpi_dimension"]
    names += ["domain", "unit", "dim_source", "licence"]
    before, after = published({}), published(dict.fromkeys(names, "meta"))
    changed = [key for key in before | after if before.get(key) != after.get(key)]
    return f"{len(changed)} differences" if len(before) > 20 else f"only {sorted(before)}"


def new_name() -> str:
    """The list licence in meta, with one other name."""

    def change(run: Publishing) -> None:
        rows = run.tables.held["gold.licence"].to_pylist()
        rows[0]["name_en"] = "A new name"
        run.tables.held["gold.licence"] = pa.Table.from_pylist(rows)

    files = published({"licence": "meta"}, change)
    found = files.get("06_published/v1/catalog/dim_licence.parquet")
    if found is None:
        return "no file dim_licence.parquet"
    names = pa.parquet.read_table(pa.BufferReader(found))["name_en"]
    return "new name in the file" if pc.any(pc.equal(names, "A new name")).as_py() else "the old name in the file"


def pairs() -> str:
    """("gold", "licence"), ("gold", table), gold(cat, "silver", "releases") and "gold.licence" in the programs."""
    files = [ROOT / "warehouse/publish.py", ROOT / "warehouse/publish_v2.py", *(ROOT / name for name in PROVES)]
    found = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        texts = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}  # descriptions
        for node in ast.walk(tree):
            parts = node.elts if isinstance(node, ast.Tuple) else node.args if isinstance(node, ast.Call) else []
            for one, two in itertools.pairwise(parts):
                named = isinstance(two, ast.JoinedStr) or (isinstance(two, ast.Constant) and isinstance(two.value, str))
                if isinstance(one, ast.Constant) and one.value in GROUPS and (named or isinstance(node, ast.Tuple)):
                    found.append(f"{path.name}:{node.lineno}")
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in texts:
                group, dot, table = node.value.partition(".")
                if group in GROUPS and dot and table.replace("_", "").isalnum() and table not in ("publish", "write"):
                    found.append(f"{path.name}:{node.lineno}")
    return f"{len(found)} matches" + (f": {', '.join(sorted(set(found)))}" if found else "")


def main() -> int:
    """All cases."""
    cases = Cases()
    cases.same("S-PUBL-016-1", "all files", found=same, expected="0 differences")
    cases.same("S-PUBL-016-2", "new name of one licence", found=new_name, expected="new name in the file")
    cases.same("S-PUBL-016-3", '("gold", "licence")', found=pairs, expected="0 matches")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
