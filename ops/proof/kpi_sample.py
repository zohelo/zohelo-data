"""The values of a KPI from its stored sample, calculated by the program of any folder of this repository.

    from ops.proof.kpi_sample import has_sample, values
    from ops.proof.store import Store

    with Store() as store:
        before = values(store, "unemployment_rate", folder_of_main)
        after = values(store, "unemployment_rate", folder_of_the_change)

A sample is ops/proof/samples/kpi_numbers/<kpi>.json: the tables of Gold that a KPI is made from, each with
a few made-up rows. The lists of KPIs, their series and units come from `folder`, and so do the programs, so a change of
any of them shows in the values. A value is {"period", "area", "source", "members", "value"}, the newest period first.
"""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from ops.proof.store import ProofError, Store, environment

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "ops" / "proof" / "samples" / "kpi_numbers"
DBT = ["dbt", "run", "--project-dir", "warehouse", "--profiles-dir", "warehouse", "--target", "prod"]
LISTS = ("unit", "unit_map", "kpi", "kpi_measure", "bridge_kpi_measure")
SECONDS = 600
CODE = """import json, sys
from ingestion.common import r2
from warehouse import kpi
name = sys.argv[1]
read = kpi.read(r2.catalog(), "gold", {name}, waits=())
if read["lost"]:
    sys.exit(f"not found: {read['lost']}")
found = kpi.rows(read["inputs"], {name}).get(name)
wanted = ["date_key", "geography_key", "source_system", "breakdown_json", "value"]
rows = found.select(wanted).to_pylist() if found is not None else []
print("VALUES " + json.dumps(rows, default=str))
"""


def has_sample(kpi: str) -> bool:
    """Is there a stored sample of this KPI?"""
    return (SAMPLES / f"{kpi}.json").is_file()


def _put(store: Store, kpi: str) -> None:
    for table, rows in json.loads((SAMPLES / f"{kpi}.json").read_text(encoding="utf-8")).items():
        typed = [
            {name: date.fromisoformat(value) if name == "date_key" else value for name, value in row.items()}
            for row in rows
        ]
        store.put(table, typed)


def _start(command: list[str], folder: Path) -> str:
    env = {**environment(), "PYTHONPATH": str(folder), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=SECONDS, check=False)
    if done.returncode:
        raise ProofError(f"a KPI was not calculated in {folder}\n{(done.stdout + done.stderr)[-2500:]}")
    return done.stdout


def values(store: Store, kpi: str, folder: Path = ROOT) -> list[dict[str, Any]]:
    """All values of the KPI by the programs and lists of this folder."""
    _put(store, kpi)
    _start([*DBT, "--select", *LISTS], folder)
    printed = _start([sys.executable, "-c", CODE, kpi], folder)
    [line] = [line for line in printed.splitlines() if line.startswith("VALUES ")]
    rows = [
        {
            "period": row["date_key"][:10],
            "area": row["geography_key"],
            "source": row["source_system"],
            "members": row["breakdown_json"],
            "value": row["value"],
        }
        for row in json.loads(line.removeprefix("VALUES "))
    ]
    order = sorted(rows, key=lambda row: (row["area"], row["source"], row["members"]))
    return sorted(order, key=lambda row: row["period"], reverse=True)
