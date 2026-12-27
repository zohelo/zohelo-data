"""Scenario check of LOAD-016: the steps of laws are loaded.

Written by the architect before the code. It lands answers of the server (ops/proof/laws.py) in the temporary store and
runs bronze.load of sejm. What it relies on:

    bronze.sejm_processes   one row per file term<t>_process_<number> (FETCH-025): entity, term, print_number (number),
                     document_type (documentType), rcl_number (rclNum), eli_id (ELI), change_date (changeDate), stages
                     (the list of steps as JSON text) and the columns that every table of this source has; all text as
                     published, a missing field is empty
    bronze.sejm_acts        one row per file act_<publisher>_<year>_<number>: entity, eli_id (ELI), entry_into_force
                     (entryIntoForce) and the same last columns
    which files      those that stand in Landing; the lists term<t>_processes are not loaded. Only files that are not in
                     the tables yet are looked up, because there are 3,000 of them
    a newer copy     of a process takes the place of the older one
    an answer without its number (number, ELI) is refused into bronze.sejm_rejected_files
    the description  of both in warehouse/models/bronze/sejm_processes.yml, a dbt source of its own with the name
                     sejm_processes, the schema bronze, "landing" under meta and the facts of LOAD-006
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.laws import act, process, reading
from ops.proof.store import Store

PROVES = [
    "ingestion/to_bronze/sejm/__init__.py",
    "ingestion/to_bronze/sejm/processes.py",
    "warehouse/models/bronze/sejm_processes.yml",
]
ROOT = Path(__file__).resolve().parents[3]
PROCESSES, ACTS = "bronze.sejm_processes", "bronze.sejm_acts"
STEPS = [reading(3, 15, 50, "całość projektu ustawy")]


def land(store: Store, entity: str, entry: Any, day: int = 1) -> None:
    """One stored answer of that day of December."""
    copy = dict.fromkeys(("version", "ingested"), f"202612{day:02d}T100000Z")
    store.land("sejm", entity, json.dumps(entry, ensure_ascii=False).encode(), **copy)


def rows(store: Store, table: str) -> list[dict[str, Any]]:
    """What is in the table."""
    return store.rows(table) if store.exists(table) else []


def law(store: Store) -> str:
    """The row of print 471."""
    (row,) = [row for row in rows(store, PROCESSES) if row["print_number"] == "471"]
    texts = [row[name] for name in ("term", "document_type", "rcl_number", "eli_id", "change_date")]
    steps = [step["stageType"] for step in json.loads(row["stages"])]
    return f"{texts}, {steps}"


def described() -> str:
    """The description of both tables."""
    content = yaml.safe_load((ROOT / PROVES[2]).read_text(encoding="utf-8"))
    (source,) = content["sources"]
    texts = {one["name"]: " ".join(one.get("description", "").split()) for one in source["tables"]}
    right = all("one row per" in text.lower() and "Identified by" in text for text in texts.values())
    named = (source["name"], source["schema"], sorted(texts), "landing" in source.get("meta", {}))
    wanted = ("sejm_processes", "bronze", ["sejm_acts", "sejm_processes"], True)
    return "described" if right and named == wanted else f"{named}: {texts}"


def main() -> int:
    """All scenarios of LOAD-016."""
    cases = Cases()
    one, two = "S-LOAD-016-1", "S-LOAD-016-2"
    with Store() as store:
        land(store, "term10_process_471", process(10, 471, act="DU/2026/1248", rcl="RM-0610-43-24", stages=STEPS))
        land(store, "term9_process_12-A", process(9, "12-A"))
        land(store, "act_DU_2026_1248", act("DU/2026/1248"))
        land(store, "term10_processes", [])
        store.step("sejm", "bronze.load")

        def counted() -> str:
            return f"{len(rows(store, PROCESSES))} processes, {len(rows(store, ACTS))} act"

        cases.same(one, "2 processes and 1 act", found=counted, expected="2 processes, 1 act")
        cases.same(
            one,
            "print 471",
            found=lambda: law(store),
            expected="['10', 'projekt ustawy', 'RM-0610-43-24', 'DU/2026/1248', '2026-12-01T10:00:00'], "
            "['Start', 'SejmReading']",
        )
        cases.same(
            one,
            "a process without act and number of the government",
            found=lambda: [
                (row["term"], row["rcl_number"], row["eli_id"])
                for row in rows(store, PROCESSES)
                if row["print_number"] == "12-A"
            ],
            expected=[("9", None, None)],
        )
        cases.same(
            one,
            "the act",
            found=lambda: [(row["eli_id"], row["entry_into_force"]) for row in rows(store, ACTS)],
            expected=[("DU/2026/1248", "2026-12-31")],
        )
        cases.same(one, "the description", found=described, expected="described")

        def newer() -> str:
            land(store, "term9_process_12-A", process(9, "12-A", act="DU/2026/1300"), day=2)
            land(store, "act_DU_2026_1300", act("DU/2026/1300", None), day=2)
            land(store, "term10_process_5", {"title": "no number"}, day=2)
            store.step("sejm", "bronze.load")
            found = sorted((row["print_number"], row["eli_id"]) for row in rows(store, PROCESSES))
            forces = sorted(str(row["entry_into_force"]) for row in rows(store, ACTS))
            refused = [row["entity"] for row in rows(store, "bronze.sejm_rejected_files") if row["entity"][-1] == "5"]
            stands = found == [("12-A", "DU/2026/1300"), ("471", "DU/2026/1248")] and forces == ["2026-12-31", "None"]
            return f"newer one {'stands' if stands else f'missing: {found}, {forces}'}, {len(refused)} refused"

        cases.same(
            two,
            "12-A published",
            found=newer,
            expected="newer one stands, 1 refused",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
