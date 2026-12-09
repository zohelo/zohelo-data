"""Dev trial for #3641: the snapshot-history fallback (macros/snapshot_history.sql) reads the gold copy when the
table is new in the stage namespace. Deleted before the merge.

dbt run of poc_build_gleif and poc_build_mf_biala_lista with gold_stage_schema = zz_dev_p2h (their stage table does
not exist there; gold resolves to production, read only). Each scratch table must hold every date_key of its
production copy, and the same rows for the dates before the current snapshot. The namespace is dropped at the end.
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import subprocess

from ingestion.common import r2
from ingestion.common.report import annotate
from ops.gold_keys import connect

ROOT = Path(__file__).resolve().parent.parent
STAGE = "zz_dev_p2h"
MODELS = {"poc_build_gleif": "build_gleif", "poc_build_mf_biala_lista": "build_mf_biala_lista"}
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))


def main() -> int:
    from warehouse.build import TOPICS

    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    problems: list[str] = []
    cat = r2.catalog()
    try:
        command = [
            "dbt",
            "run",
            "--target",
            "prod",
            "--project-dir",
            "warehouse",
            "--profiles-dir",
            "warehouse",
            "--select",
            "poc_map_geography",
            *MODELS,
            "--vars",
            json.dumps({"topics": TOPICS, "gold_stage_schema": STAGE}),
        ]
        run = subprocess.run(command, capture_output=True, text=True, cwd=ROOT)
        (OUT / "dbt_run.log").write_text(run.stdout + run.stderr)
        if run.returncode:
            problems.append(f"dbt run exit {run.returncode}: {(run.stdout + run.stderr)[-1500:]}")
        con = connect()
        for table in MODELS.values():
            if run.returncode:
                break
            new, old = f"r2.{STAGE}.{table}", f"r2.gold.{table}"
            stats = {}
            for name, rel in (("new", new), ("old", old)):
                stats[name] = con.execute(
                    f"select count(*), count(distinct date_key), min(date_key), max(date_key) from {rel}"
                ).fetchone()
            cut = stats["new"][3]
            stats["old_dates_missing"] = con.execute(
                f"select count(*) from (select distinct date_key from {old} except select distinct date_key from {new})"
            ).fetchone()[0]
            stats["held_rows_differ"] = con.execute(
                f"select count(*) from ((select * from {old} where date_key < '{cut}' except all "
                f"select * from {new} where date_key < '{cut}') union all (select * from {new} where date_key < "
                f"'{cut}' except all select * from {old} where date_key < '{cut}'))"
            ).fetchone()[0]
            report[table] = stats
            if stats["new"][1] < 2 and stats["old"][1] >= 2:
                problems.append(f"{table}: history lost {stats}")
            if stats["held_rows_differ"]:
                problems.append(f"{table}: held rows differ {stats}")
    except Exception as exc:
        problems.append(f"{type(exc).__name__}: {str(exc)[-1500:]}")
    finally:
        dropped = []
        with contextlib.suppress(Exception):
            for ident in cat.list_tables(STAGE):
                cat.drop_table(ident)
                dropped.append(".".join(ident))
        with contextlib.suppress(Exception):
            cat.drop_namespace(STAGE)
        report["dropped"] = dropped
    report["problems"] = problems
    (OUT / "p2_history_trial.json").write_text(json.dumps(report, indent=1, default=str))
    annotate("error" if problems else "notice", "p2 history trial", report)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
