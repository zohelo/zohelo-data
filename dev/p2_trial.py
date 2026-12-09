"""Dev trial for #3641 (Gold redesign P2 PR 2). Deleted before the merge.

Usage: python -m dev.p2_trial

1. dbt run of poc_map_geography and three Gold blocks with gold_stage_schema = zz_dev_p2_stage (their gold parents
   resolve to production gold, read only): the new namespace is created and written by dbt-duckdb.
2. Each scratch table against its production copy in gold, by EXCEPT ALL both ways and row counts.
3. The compiled SQL of the new poc_dim_geography, run read-only against production: its old columns equal
   gold.dim_geography exactly, plus one `_U` row; geography_sk unique and not null.
4. The scratch namespace is dropped (also on failure).

Output: $DEV_OUTPUT_DIR/p2_trial.json and annotations.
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
STAGE = "zz_dev_p2_stage"
MODELS = {"poc_map_geography": "map_geography", "poc_build_wdi": "build_wdi", "poc_build_nbp": "build_nbp",
          "poc_build_knf_banking": "build_knf_banking"}  # fmt: skip
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))


def dbt(*args: str) -> subprocess.CompletedProcess:
    from warehouse.build import TOPICS

    command = ["dbt", *args, "--target", "prod", "--project-dir", "warehouse", "--profiles-dir", "warehouse",
               "--vars", json.dumps({"topics": TOPICS, "gold_stage_schema": STAGE})]  # fmt: skip
    done = subprocess.run(command, capture_output=True, text=True, cwd=ROOT)
    (OUT / f"dbt_{args[0]}.log").write_text(done.stdout + done.stderr)
    return done


def drop(cat) -> list[str]:
    dropped = []
    for _ in range(2):
        with contextlib.suppress(Exception):
            for ident in cat.list_tables(STAGE):
                cat.drop_table(ident)
                dropped.append(".".join(ident))
    with contextlib.suppress(Exception):
        cat.drop_namespace(STAGE)
    return dropped


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    problems: list[str] = []
    cat = r2.catalog()
    try:
        run = dbt("run", "--select", *MODELS)
        report["dbt_run_exit"] = run.returncode
        if run.returncode:
            problems.append(f"dbt run exit {run.returncode}: {(run.stdout + run.stderr)[-1500:]}")
        con = connect()
        tables = {}
        for model, table in MODELS.items():
            if run.returncode:
                break
            new, old = f"r2.{STAGE}.{table}", f"r2.gold.{table}"
            counts = con.execute(f"select (select count(*) from {new}), (select count(*) from {old})").fetchone()
            only_new = con.execute(f"select count(*) from (select * from {new} except all select * from {old})")
            only_old = con.execute(f"select count(*) from (select * from {old} except all select * from {new})")
            tables[table] = {"rows": list(counts), "only_new": only_new.fetchone()[0], "only_old": only_old.fetchone()[0]}
            if tables[table]["only_new"] or tables[table]["only_old"] or counts[0] != counts[1]:
                problems.append(f"{table}: {tables[table]}")
        report["tables"] = tables
        comp = dbt("compile", "--select", "poc_dim_geography")
        report["dbt_compile_exit"] = comp.returncode
        compiled = next((ROOT / "warehouse/target/compiled").rglob("poc_dim_geography.sql"), None)
        if comp.returncode or compiled is None:
            problems.append(f"compile of poc_dim_geography failed: {(comp.stdout + comp.stderr)[-1500:]}")
        else:
            sql = compiled.read_text()
            report["compiled_head"] = sql[:300]  # relations are "r2"."<namespace>"."<table>", as attached here
            con.execute(f"create temp table geo_new as {sql}")
            cols = [r[0] for r in con.execute("select column_name from (describe r2.gold.dim_geography)").fetchall()]
            sel = ", ".join(f'"{c}"' for c in cols)
            geo = {
                "rows_new": con.execute("select count(*) from geo_new").fetchone()[0],
                "rows_old": con.execute("select count(*) from r2.gold.dim_geography").fetchone()[0],
                "only_new": con.execute(
                    f"select list(geography_key) from (select {sel} from geo_new except all "
                    f"select {sel} from r2.gold.dim_geography)"
                ).fetchone()[0],
                "only_old": con.execute(
                    f"select count(*) from (select {sel} from r2.gold.dim_geography except all select {sel} from geo_new)"
                ).fetchone()[0],
                "sk_distinct": con.execute("select count(distinct geography_sk) from geo_new").fetchone()[0],
                "sk_null": con.execute("select count(*) from geo_new where geography_sk is null").fetchone()[0],
                "special": con.execute(
                    "select list(geography_key order by geography_key) from geo_new where is_special"
                ).fetchone()[0],
            }
            report["dim_geography"] = geo
            if geo["only_new"] != ["_U"] or geo["only_old"] or geo["sk_null"] or geo["sk_distinct"] != geo["rows_new"]:
                problems.append(f"dim_geography: {geo}")
    except Exception as exc:  # noqa: BLE001 - reported, then the namespace is dropped
        problems.append(f"{type(exc).__name__}: {str(exc)[-1500:]}")
    finally:
        report["dropped"] = drop(cat)
    report["problems"] = problems
    (OUT / "p2_trial.json").write_text(json.dumps(report, indent=1, default=str))
    annotate("error" if problems else "notice", "p2 trial", report)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
