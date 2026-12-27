"""Scenario check of OPER-033: the lists of codes and settings stand in the group meta and no longer in Gold.

Written by the architect before the code. In warehouse/dbt_project.yml the lists (the seeds, and the folder
models/gold/seed_rows) get the group "{{ var('gold_schema', 'meta') }}": meta in every day's build, and the group of the
trial in a trial, as before. No program changes: each asks warehouse/build_parts/table_group.py for the group.
"""

from __future__ import annotations

import ast
import csv
import importlib
import json
from pathlib import Path
import re
import sys
from typing import Any

from ops.proof.cases import Cases
from ops.proof.models import once
from ops.proof.store import Store
from ops.proof.tables import tables

PROVES = ["warehouse/dbt_project.yml"]
ROOT = Path(__file__).resolve().parents[3]
WAREHOUSE = ROOT / "warehouse"
LISTS = sorted(
    {path.stem for path in (WAREHOUSE / "seeds").glob("*.csv")}
    | {path.stem for path in (WAREHOUSE / "models/gold/seed_rows").glob("*.sql")}
)
OLD = re.compile(rf"\bgold(?:\.|['\"],\s*['\"])({'|'.join(LISTS)})\b")
TRIAL = "zz_dev_lists"
MODELS = "unit licence unit_map kpi kpi_measure frequency bridge_kpi_measure"
MEASURES = [("eurostat:UNE_RT_A:PC_ACT", "PC_ACT"), ("eurostat:NAMA_10_GDP:CP_MEUR:B1GQ", "CP_MEUR")]


def build(store: Store, variables: dict[str, str]) -> None:
    """Builds the lists and gold.bridge_kpi_measure, which is made from four of them and two measures."""
    measure = {"source_system": "eurostat", "activated": True}
    rows = [measure | {"measure_key": key, "unit_key": unit} for key, unit in MEASURES]
    store.put(f"{variables.get('gold_schema', 'gold')}.dim_measure", rows)
    command = [str(Path(sys.executable).with_name("dbt")), "run", "--select", *MODELS.split()]
    options = ["--vars", json.dumps(variables), "--project-dir", "warehouse", "--profiles-dir", "warehouse"]
    store.program([*command, *options])
    store.program([*command[:1], "seed", *command[2:], *options])


def where(store: Store, groups: tuple[str, ...]) -> str:
    """Where the three lists stand."""
    names = ("unit", "licence", "frequency")
    return ", ".join(f"{group}.{name}" for name in names for group in groups if store.exists(f"{group}.{name}"))


def file_rows(name: str) -> int:
    """How many rows the files of a list have."""
    files = [*WAREHOUSE.glob(f"seed_rows/{name}/*.csv"), *WAREHOUSE.glob(f"seeds/{name}.csv")]
    return sum(len(list(csv.DictReader(path.open(encoding="utf-8")))) for path in files)


def differences(store: Store) -> str:
    """The bridge made from the lists in meta, against the one of a build where everything stands in one group."""
    now, before = store.rows("gold.bridge_kpi_measure"), store.rows(f"{TRIAL}.bridge_kpi_measure")
    if not now:
        return "no rows"
    return f"{len([row for row in now if row not in before]) + abs(len(now) - len(before))} differences"


def code(path: Path) -> str:
    """The text of a program without its explanations."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".sql":
        return re.sub(r"\{#.*?#\}|/\*.*?\*/|--[^\n]*", "", text, flags=re.S)
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            node.value.value = ""
    return ast.unparse(tree)


def old_addresses() -> str:
    """Programs that name an old address, and lists that table_group still finds in Gold."""
    group = importlib.import_module("warehouse.build_parts.table_group").group
    found = []
    for folder in ("ingestion", "ops", "warehouse"):
        for path in sorted([*(ROOT / folder).rglob("*.py"), *(ROOT / folder).rglob("*.sql")]):
            name = path.relative_to(ROOT).as_posix()
            if not name.startswith("ops/proof/") and "target/" not in name and OLD.search(code(path)):
                found.append(name)
    found += [name for name in LISTS if group(name) == "gold"]
    return f"{len(found)} matches" + "".join(f", {name}" for name in found[:5])


def published() -> str:
    """The rows of topic_kpi that publishing reads for topics.json, when only the new table exists."""
    module = importlib.import_module("warehouse.publish_parts.tables_v1")
    row = {"topic_key": "prices", "kpi_key": "inflation"}
    with tables({"meta.topic_kpi": [row, row | {"kpi_key": "changed"}]}) as catalog:
        reads = module.support_reads("gold", production=True)
        wanted = [key for key in reads if key[1] == "topic_kpi"]
        held, missing, _ = module.read_tables(catalog, wanted, set(wanted), waits=())
    changed = sum(found["kpi_key"] == "changed" for table in held.values() for found in table.to_pylist())
    return f"{changed} changed row in the file, {len(missing)} tables missed"


def main() -> int:
    """All scenarios of OPER-033."""
    cases = Cases()
    with Store() as store:

        def both() -> str:
            build(store, {})
            return "built"

        def in_trial() -> str:
            build(store, {"gold_schema": TRIAL})
            return "built"

        daily, trial = once(both), once(in_trial)

        def after(make: Any, look: Any) -> Any:
            return lambda: make() and look()

        cases.same(
            "S-OPER-033-1",
            "unit, licence, frequency",
            found=after(daily, lambda: where(store, ("gold", "meta"))),
            expected="meta.unit, meta.licence, meta.frequency",
        )
        cases.same(
            "S-OPER-033-1",
            "every row of the files",
            found=after(daily, lambda: [len(store.rows(f"meta.{name}")) for name in ("unit", "licence", "frequency")]),
            expected=[file_rows(name) for name in ("unit", "licence", "frequency")],
        )
        cases.same(
            "S-OPER-033-4",
            "trial",
            found=after(trial, lambda: where(store, (TRIAL,)).replace(f"{TRIAL}.", "")),
            expected="unit, licence, frequency",
        )
        cases.same(
            "S-OPER-033-2",
            "a table made from four lists",
            found=after(
                daily, lambda: trial() and differences(store) + (" in meta" if store.exists("meta.unit") else "")
            ),
            expected="0 differences in meta",
        )
    group = importlib.import_module
    wanted = f'{{"gold_schema": "{TRIAL}"}}'

    def groups(variables: str) -> set[str]:
        from unittest import mock

        with mock.patch.dict("os.environ", {"WAREHOUSE_VARIABLES": variables} if variables else {}):
            return {group("warehouse.build_parts.table_group").group(name) for name in LISTS}

    cases.same("S-OPER-033-1", "all lists", found=lambda: groups(""), expected={"meta"})
    cases.same(
        "S-OPER-033-4",
        "all lists stand in the zz_dev group, not in meta",
        found=lambda: (groups(wanted), groups("")),
        expected=({TRIAL}, {"meta"}),
    )
    cases.same("S-OPER-033-3", "gold.licence", found=old_addresses, expected="0 matches")
    cases.same(
        "S-OPER-033-5",
        "1 changed row",
        found=published,
        expected="1 changed row in the file, 0 tables missed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
