"""Scenario check of OPER-075: the lists of codes and settings stand in the group meta and no longer in Gold.

Written by the architect before the code. In warehouse/dbt_project.yml the lists (the seeds, and the folder
models/gold/seed_rows) get the group "{{ var('gold_schema', 'meta') }}": meta in every day's build, and the group of the
trial in a trial, as before. No program changes: each asks warehouse/build_parts/table_group.py for the group.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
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
    """All scenarios of OPER-075."""
    cases = Cases()
    with Store() as store:

        def both() -> str:
            build(store, {})
            return "built"

        def in_trial() -> str:
            build(store, {"gold_schema": TRIAL})
            return "built"

        _daily, trial = once(both), once(in_trial)

        def after(make: Any, look: Any) -> Any:
            return lambda: make() and look()

        cases.same(
            "S-OPER-075-4",
            "trial",
            found=after(trial, lambda: where(store, (TRIAL,)).replace(f"{TRIAL}.", "")),
            expected="unit, licence, frequency",
        )
    group = importlib.import_module
    wanted = f'{{"gold_schema": "{TRIAL}"}}'

    def groups(variables: str) -> set[str]:
        from unittest import mock

        with mock.patch.dict("os.environ", {"WAREHOUSE_VARIABLES": variables} if variables else {}):
            return {group("warehouse.build_parts.table_group").group(name) for name in LISTS}

    cases.same(
        "S-OPER-075-4",
        "all lists stand in the zz_dev group, not in meta",
        found=lambda: (groups(wanted), groups("")),
        expected=({TRIAL}, {"meta"}),
    )
    cases.same(
        "S-OPER-075-5",
        "1 changed row",
        found=published,
        expected="1 changed row in the file, 0 tables missed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
