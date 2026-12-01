"""Dev trial for #2797: snapshot history in the Gold build stages of gleif and mf_biala_lista.

Usage: python -m dev.snapshot_history_trial

Read only: nothing is written to R2. `dbt compile --target prod` gives the SQL dbt would run (the production table
`this` exists, so the held-history branch of macros/snapshot_history.sql is compiled in). Each step runs that SQL in
a local DuckDB with production Silver read through the attached R2 catalog, the relation of `this` pointed at a
local table:
  run1   this = the production table now (one snapshot date): the result must equal it row for row
  run2   this = run1 moved back 7 days (a previous build): the kept series get 2 dates, the others 1
  run3   this = run2 moved back another 7 days: the kept series get 3 dates
  empty  (MF only) the Silver tables replaced by empty ones: every held row stays, nothing is added
Checks: duplicates by series_key x date_key, rows per date, kept series per date, values carried unchanged,
Poland's totals.

Output: $DEV_OUTPUT_DIR/snapshot_history_trial.json and at most 8 annotations.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import duckdb

from ingestion.common import r2

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
SERIES_KEY = (
    "measure_key || '|' || geography_key || case when geography_key = '_X' then ':' "
    "|| coalesce(geography_source_code, '') else '' end || '|' || breakdown_json"
)
MODELS = {"poc_build_gleif": "is_total", "poc_build_mf_biala_lista": "true"}
MAP = "poc_map_geography"


def annotate(level: str, title: str, data) -> None:
    from ingestion.common.report import annotate as report

    report(level, title, data)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("SET preserve_insertion_order = false")
    con.execute("SET memory_limit = '10GB'")
    con.execute("SET temp_directory = '/tmp/duckdb_trial'")
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg;")
    endpoint = r2.req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute("CREATE SECRET r2_catalog (TYPE iceberg, TOKEN ?)", [r2.req("STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN")])
    con.execute(
        "CREATE SECRET r2_files (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [r2.req("STORAGE_WRITE_ACCESS_KEY"), r2.req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    con.execute(
        "ATTACH ? AS r2 (TYPE iceberg, SECRET r2_catalog, ENDPOINT ?)",
        [r2.req("STORAGE_LAKEHOUSE_CATALOG_NAME"), r2.req("STORAGE_LAKEHOUSE_CATALOG_URL")],
    )
    return con


def compiled() -> tuple[dict, dict]:
    proc = subprocess.run(
        ["dbt", "compile", "--profiles-dir", ".", "--target", "prod", "--select", *MODELS, MAP],
        cwd=ROOT / "warehouse",
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError("dbt compile failed: " + proc.stdout[-2500:])
    manifest = json.loads((ROOT / "warehouse/target/manifest.json").read_text())
    out = {}
    for node in manifest["nodes"].values():
        if node.get("resource_type") == "model" and node["name"] in (*MODELS, MAP):
            out[node["name"]] = {"sql": node["compiled_code"], "relation": node["relation_name"]}
    sources = {s["name"]: s["relation_name"] for s in manifest["sources"].values()}
    return out, sources


def q(con, sql: str):
    return con.execute(sql).fetchall()


def shift(con, src: str, dst: str, days: int) -> None:
    """dst = src with every date moved back `days` days (a previous build of the table)."""
    con.execute(
        f"create or replace table {dst} as select * replace ("
        f"cast(date_key - interval {days} day as date) as date_key, "
        f"cast(cast(date_key - interval {days} day as date) as varchar) as period_label) from {src}"
    )


def summary(con, table: str, keep: str) -> dict:
    dup = q(con, f"select count(*) from (select {SERIES_KEY}, date_key from {table} group by all having count(*) > 1)")
    per_date = q(
        con,
        f"select cast(date_key as varchar), count(*), count(*) filter (where {keep}) from {table} "
        "group by 1 order by 1",
    )
    return {
        "rows": q(con, f"select count(*) from {table}")[0][0],
        "duplicates": dup[0][0],
        "per_date": [list(r) for r in per_date],
    }


def series_dates(con, table: str, keep: str) -> dict:
    """kept and other series: the number of series by their count of dates."""
    rows = q(
        con,
        f"select kept, n, count(*) from (select {SERIES_KEY} as s, bool_or({keep}) as kept, "
        f"count(distinct date_key) as n from {table} group by 1) group by all order by all",
    )
    return {f"{'kept' if r[0] else 'other'}:{r[1]}_dates": r[2] for r in rows}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    problems: list[str] = []
    t0 = time.monotonic()
    models, sources = compiled()
    con = connect()
    con.execute("create table map_geo as " + models[MAP]["sql"])
    map_relation = models[MAP]["relation"]

    for name, keep in MODELS.items():
        rel = models[name]["relation"]
        sql = models[name]["sql"].replace(map_relation, "map_geo")
        r: dict = {"relation": rel, "held_branch_compiled": f"from {rel} as held" in sql}
        if not r["held_branch_compiled"]:
            problems.append(f"{name}: the held-history branch is not in the compiled SQL")
        con.execute(f"create or replace table prod as select * from {rel}")
        r["prod"] = summary(con, "prod", keep)

        def run(this: str, out: str, body: str = sql, rel: str = rel) -> None:
            con.execute(f"create or replace table {out} as " + body.replace(rel, this))

        run("prod", "run1")
        r["run1"] = summary(con, "run1", keep)
        diff = q(
            con,
            "select (select count(*) from (select * from run1 except all select * from prod)), "
            "(select count(*) from (select * from prod except all select * from run1))",
        )[0]
        r["run1_vs_prod"] = {"only_run1": diff[0], "only_prod": diff[1]}
        if diff != (0, 0):
            problems.append(f"{name}: run1 differs from production ({diff})")

        shift(con, "run1", "prev1", 7)
        run("prev1", "run2")
        r["run2"] = summary(con, "run2", keep)
        r["run2_series"] = series_dates(con, "run2", keep)
        kept1 = q(con, f"select count(*) from run1 where {keep}")[0][0]
        if r["run2"]["rows"] != r["run1"]["rows"] + kept1:
            problems.append(f"{name}: run2 rows {r['run2']['rows']} != run1 + kept {r['run1']['rows'] + kept1}")
        carried = q(
            con,
            f"select count(*) from (select * from prev1 where {keep} except all "
            "select * from run2 where date_key < (select min(date_key) from run1))",
        )[0][0]
        r["run2_held_rows_changed"] = carried
        if carried:
            problems.append(f"{name}: {carried} held rows not carried unchanged")

        shift(con, "run2", "prev2", 7)
        run("prev2", "run3")
        r["run3"] = summary(con, "run3", keep)
        r["run3_series"] = series_dates(con, "run3", keep)
        for step in ("run1", "run2", "run3"):
            if r[step]["duplicates"]:
                problems.append(f"{name}: {step} has duplicates by series_key x date_key")

        if name == "poc_build_mf_biala_lista":
            body = sql
            for src in ("biala_lista_taxpayer_hashes", "biala_lista_masks"):
                con.execute(f"create or replace table empty_{src} as select * from {sources[src]} limit 0")
                body = body.replace(sources[src], f"empty_{src}")
            run("run2", "empty_run", body)
            r["empty_current"] = summary(con, "empty_run", keep)
            if r["empty_current"]["rows"] != r["run2"]["rows"]:
                problems.append(f"{name}: an empty Silver did not keep every held row")

        r["poland"] = [
            [str(x[0]), x[1], x[2], x[3]]
            for x in q(
                con,
                "select date_key, measure_key, breakdown_json, value from run3 where geography_key = 'PL' and is_total "
                "and (measure_key like '%:ISSUED' or measure_key like '%:_T' or measure_key like 'mf_%') "
                "order by measure_key, breakdown_json, date_key",
            )
        ][:14]
        report[name] = r

    report["seconds"] = round(time.monotonic() - t0)
    report["problems"] = problems
    (OUT / "snapshot_history_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    annotate("error" if problems else "notice", "snapshot history trial: problems", problems or ["none"])
    for name in MODELS:
        r = report[name]
        annotate(
            "notice",
            f"snapshot history trial: {name} runs",
            {k: r[k] for k in ("held_branch_compiled", "prod", "run1", "run1_vs_prod", "run2_held_rows_changed")},
        )
        annotate(
            "notice",
            f"snapshot history trial: {name} history",
            {k: r[k] for k in ("run2", "run2_series", "run3", "run3_series", "empty_current") if k in r},
        )
        annotate("notice", f"snapshot history trial: {name} Poland", r["poland"])
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
