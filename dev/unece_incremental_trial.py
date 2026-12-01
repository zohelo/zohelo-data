"""Dev trial for #2833 / D44: silver.unece_observations incremental per table (strategy silver_units, unit table_id).

Usage: python -m dev.unece_incremental_trial

Production is read only. Everything is written to the scratch namespace zz_dev_unece2833, dropped at the end
(also on failure). On the runner only (never committed): warehouse/models/bronze/unece.yml points the source at
scratch copies of bronze.unece_observations and bronze.unece_codes and profiles.yml's target `trial` at the
scratch namespace.

Steps (each a `dbt run --target trial --select unece_observations`):
  full    no var changed_blocks: full refresh; compared with production silver.unece_observations
  noop    changed_blocks = []: incremental run with no table changed -> rows unchanged, no new snapshot
  revise  the scratch Bronze copy of ONE PART of a table landed in parts is replaced by a "new copy" (later
          ingested_at and source_version, other raw_sha256 with its code rows, Poland's values + 1, every 50th row
          dropped), as a Bronze load of a new file does
  incr    changed_blocks = []: incremental -> the whole table of that part (all its parts) replaced, the other
          tables exact; dbt test of the model; the gold.observations scan path exact against DuckDB's read
  full2   full refresh again: exact against the incremental table (the proof that incremental == full)

Output: $DEV_OUTPUT_DIR/unece_incremental_trial.json and at most 7 annotations.
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import duckdb

from ingestion.common import r2

ROOT = Path(__file__).resolve().parent.parent
NAMESPACE = "zz_dev_unece2833"
BRONZE = "bronze_unece_observations"
CODES = "bronze_unece_codes"
MODEL = "unece_observations"
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
SOURCE_YML = ROOT / "warehouse/models/bronze/unece.yml"
PROFILES = ROOT / "warehouse/profiles.yml"


def annotate(level: str, title: str, data: dict) -> None:
    from ingestion.common.report import annotate as report

    report(level, title, data)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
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


def drop_namespace(cat) -> list[str]:
    dropped = []
    for _ in range(2):
        with contextlib.suppress(Exception):
            for ident in cat.list_tables(NAMESPACE):
                cat.drop_table(ident)
                dropped.append(".".join(ident))
    with contextlib.suppress(Exception):
        cat.drop_namespace(NAMESPACE)
    return dropped


def redirect() -> None:
    """Runner only: the source at the scratch Bronze copy, the trial target at the scratch namespace."""
    text = SOURCE_YML.read_text()
    assert "  schema: bronze\n" in text and "  - name: unece_observations\n" in text
    assert "  - name: unece_codes\n" in text
    text = text.replace("  schema: bronze\n", f"  schema: {NAMESPACE}\n", 1)
    for entry, ident in (("  - name: unece_observations\n", BRONZE), ("  - name: unece_codes\n", CODES)):
        text = text.replace(entry, f"{entry}    identifier: {ident}\n")
    SOURCE_YML.write_text(text)
    profiles = PROFILES.read_text()
    assert "schema: zz_dbt_trial" in profiles
    PROFILES.write_text(profiles.replace("schema: zz_dbt_trial", f"schema: {NAMESPACE}"))


def dbt(command: str, variables: dict, step: str) -> dict:
    from warehouse.build import TOPICS

    args = [
        "dbt", command, "--target", "trial", "--project-dir", "warehouse", "--profiles-dir", "warehouse",
        "--select", MODEL, "--vars", json.dumps({"topics": TOPICS, **variables}),
    ]  # fmt: skip
    started = time.time()
    done = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    results = json.loads((ROOT / "warehouse/target/run_results.json").read_text()).get("results", [])
    out = {"exit": done.returncode, "seconds": round(time.time() - started, 1)}
    bad = {r["unique_id"].split(".")[-1][:60]: str(r.get("message"))[:200] for r in results if r["status"] not in
           ("success", "pass")}  # fmt: skip
    if bad:
        out["not_ok"] = bad
    out["results"] = len(results)
    (OUT / f"dbt_{step}_{command}.log").write_text(done.stdout + done.stderr)
    return out


def state(cat) -> dict:
    table = cat.load_table((NAMESPACE, MODEL))
    snap = table.current_snapshot()
    s = snap.summary if snap else None
    return {
        "snapshot_id": snap.snapshot_id if snap else None,
        "records": int(s["total-records"] or 0) if s else 0,
        "position_deletes": int(s["total-position-deletes"] or 0) if s else 0,
        "data_files": int(s["total-data-files"] or 0) if s else 0,
        "delete_files": int(s["total-delete-files"] or 0) if s else 0,
    }


def diff(con, left: str, right: str, where: str = "true") -> list[int]:
    """[rows left, only in left, only in right], every column compared as text."""
    a = f"(select columns(*)::varchar from {left} where {where})"
    b = f"(select columns(*)::varchar from {right} where {where})"
    return list(
        con.execute(
            f"select (select count(*) from {left} where {where}), "
            f"(select count(*) from ({a} except all {b})), (select count(*) from ({b} except all {a}))"
        ).fetchone()
    )


def per_table(con, table: str) -> dict:
    return {t: [n, e, str(at)] for t, n, e, at in con.execute(
        f"select table_id, count(*), count(distinct entity), max(ingested_at) from {table} group by 1 order by 1"
    ).fetchall()}  # fmt: skip


def poland(con, table: str, tables: list[str]) -> list:
    """The newest three Poland (M49 616) values of each given table, first series by key."""
    out = []
    for table_id in tables:
        out += [
            list(map(str, r))
            for r in con.execute(
                f"select table_id, entity, series_key, time_period, obs_value, area_name from {table} "
                "where area_code = '616' and table_id = ? and series_key = (select min(series_key) from "
                f"{table} where area_code = '616' and table_id = ?) order by time_period desc limit 3",
                [table_id, table_id],
            ).fetchall()
        ]
    return out


def main() -> int:
    from ingestion.common.r2 import catalog
    from warehouse import changed, observations

    OUT.mkdir(parents=True, exist_ok=True)
    cat = catalog()
    db = {"con": connect()}
    report: dict = {"namespace": NAMESPACE, "steps": {}}
    problems: list[str] = []
    silver = f"r2.{NAMESPACE}.{MODEL}"
    try:
        report["leftover_dropped"] = drop_namespace(cat)
        redirect()
        con = db["con"]
        con.execute(f"create schema r2.{NAMESPACE}")
        con.execute(f"create table r2.{NAMESPACE}.{BRONZE} as select * from r2.bronze.unece_observations")
        con.execute(f"create table r2.{NAMESPACE}.{CODES} as select * from r2.bronze.unece_codes")
        report["bronze_rows"] = con.execute(f"select count(*) from r2.{NAMESPACE}.{BRONZE}").fetchone()[0]
        # the revised entity: one part of a table landed in parts (the unit is the table, not the entity)
        part = con.execute(
            "with p as (select entity, split_part(entity, '__p', 1) as table_id, count(*) as n "
            "from r2.silver.unece_observations where entity like '%\\_\\_p%' escape '\\' group by 1, 2), "
            "t as (select table_id, count(*) as parts from p group by 1) "
            "select p.entity, p.table_id from p join t using (table_id) order by t.parts desc, p.n, p.entity limit 1"
        ).fetchone()
        revised, revised_table = part if part else (None, None)
        if revised is None:
            problems.append("no table landed in parts in production Silver")
            raise RuntimeError("no part entity")
        other = con.execute(
            "select table_id from r2.silver.unece_observations where area_code = '616' and table_id <> ? "
            "group by 1 order by count(*) desc limit 1",
            [revised_table],
        ).fetchone()[0]
        report["revised"] = {"entity": revised, "table_id": revised_table, "other_table": other}

        def run(name: str, variables: dict) -> dict:
            data = {"dbt": dbt("run", variables, name)}
            db["con"].close()  # a new connection reads the catalog again after dbt's commit
            db["con"] = connect()
            if data["dbt"]["exit"]:
                problems.append(f"{name}: dbt run exit {data['dbt']['exit']}")
            data["state"] = state(cat)
            data["rows"] = db["con"].execute(f"select count(*) from {silver}").fetchone()[0]
            report["steps"][name] = data
            return data

        full = run("full", {})
        tables = per_table(db["con"], silver)
        full["tables"] = len(tables)
        full["revised_table"] = tables.get(revised_table)
        full["vs_production"] = diff(db["con"], silver, "r2.silver.unece_observations")
        # production Silver was built from the Bronze of its last build: tables with a newer Bronze copy since then
        # differ in their provenance columns only; the value columns must match
        cols = "columns(lambda c: c not in ('raw_sha256', 'source_version', 'ingested_at'))::varchar"
        prod = "r2.silver.unece_observations"
        full["vs_production_values"] = list(
            db["con"]
            .execute(
                f"select (select count(*) from (select {cols} from {silver} except all select {cols} from {prod})), "
                f"(select count(*) from (select {cols} from {prod} except all select {cols} from {silver}))"
            )
            .fetchone()
        )
        full["provenance_by_table"] = [
            list(map(str, r))
            for r in db["con"]
            .execute(
                f"with t as (select table_id, count(*) n, max(ingested_at) as copy_at from {silver} group by 1), "
                f"p as (select table_id, count(*) n, max(ingested_at) as copy_at from {prod} group by 1) "
                "select t.table_id, t.n, p.n, t.copy_at, p.copy_at from t full join p using (table_id) "
                "where t.copy_at is distinct from p.copy_at or t.n is distinct from p.n order by 1"
            )
            .fetchall()
        ]
        if any(full["vs_production_values"]):
            problems.append(f"full: value columns differ from production {full['vs_production_values']}")
        full["poland_production"] = poland(db["con"], "r2.silver.unece_observations", [revised_table, other])
        full["poland"] = poland(db["con"], silver, [revised_table, other])
        db["con"].execute(f"create table r2.{NAMESPACE}.after_full as select * from {silver}")
        report["types"] = {f.name: str(f.field_type) for f in cat.load_table((NAMESPACE, MODEL)).schema().fields}

        noop = run("noop", {"changed_blocks": []})
        noop["vs_full"] = diff(db["con"], silver, f"r2.{NAMESPACE}.after_full")
        noop["same_snapshot"] = noop["state"]["snapshot_id"] == full["state"]["snapshot_id"]
        if noop["vs_full"][1] or noop["vs_full"][2]:
            problems.append(f"noop: table changed {noop['vs_full']}")

        bronze = f"r2.{NAMESPACE}.{BRONZE}"
        codes = f"r2.{NAMESPACE}.{CODES}"
        db["con"].execute(
            f"create table r2.{NAMESPACE}.revised as select * replace ("
            "ingested_at + interval 1 day as ingested_at, source_version || '~dev' as source_version, "
            "'dev2833' || raw_sha256 as raw_sha256, "
            "case when list_contains(string_split(series_key, '|'), '616') "
            "and try_cast(obs_value as double) is not null "
            "then cast(try_cast(obs_value as double) + 1 as varchar) else obs_value end as obs_value) "
            f"from {bronze} where entity = ? and source_row_number % 50 <> 0",
            [revised],
        )
        db["con"].execute(
            f"create table r2.{NAMESPACE}.revised_codes as select * replace ("
            "ingested_at + interval 1 day as ingested_at, source_version || '~dev' as source_version, "
            f"'dev2833' || raw_sha256 as raw_sha256) from {codes} where entity = ?",
            [revised],
        )
        db["con"].execute("begin transaction")
        db["con"].execute(f"delete from {bronze} where entity = ?", [revised])
        db["con"].execute(f"insert into {bronze} select * from r2.{NAMESPACE}.revised")
        db["con"].execute("commit")
        db["con"].execute("begin transaction")
        db["con"].execute(f"delete from {codes} where entity = ?", [revised])
        db["con"].execute(f"insert into {codes} select * from r2.{NAMESPACE}.revised_codes")
        db["con"].execute("commit")
        report["revise"] = {"rows": db["con"].execute(
            f"select count(*) from {bronze} where entity = ?", [revised]).fetchone()[0]}  # fmt: skip

        incr = run("incr", {"changed_blocks": []})
        incr["test"] = dbt("test", {"changed_blocks": []}, "incr")
        if incr["test"]["exit"]:
            problems.append(f"incr: dbt test exit {incr['test']['exit']}")
        incr["revised_table"] = per_table(db["con"], silver).get(revised_table)
        where_other = f"table_id <> '{revised_table}'"
        where_same = f"table_id = '{revised_table}'"
        incr["others_vs_full"] = diff(db["con"], silver, f"r2.{NAMESPACE}.after_full", where_other)
        if incr["others_vs_full"][1] or incr["others_vs_full"][2]:
            problems.append(f"incr: other tables changed {incr['others_vs_full']}")
        incr["revised_table_vs_full"] = diff(db["con"], silver, f"r2.{NAMESPACE}.after_full", where_same)
        incr["other_parts_vs_full"] = diff(
            db["con"], silver, f"r2.{NAMESPACE}.after_full", f"{where_same} and entity <> '{revised}'"
        )
        if incr["other_parts_vs_full"][1] or incr["other_parts_vs_full"][2]:
            problems.append(f"incr: the table's other parts changed {incr['other_parts_vs_full']}")
        incr["labels_missing_revised"] = (
            db["con"]
            .execute(f"select count(*) from {silver} where entity = ? and labels_json like '%null%'", [revised])
            .fetchone()[0]
        )
        incr["poland"] = poland(db["con"], silver, [revised_table, other])
        added = incr["state"]["position_deletes"] - noop["state"]["position_deletes"]
        incr["position_deletes_added"] = added
        if added != full["revised_table"][0]:
            problems.append(f"incr: {added} position deletes, expected the table's {full['revised_table'][0]}")
        # the gold.observations path for a dbt Silver table with delete files
        table = cat.load_table((NAMESPACE, MODEL))
        data_files, delete_files = observations.dbt_table_files(table)
        local = observations.scan_local(
            {"table": [NAMESPACE, MODEL], "snapshot_id": table.current_snapshot().snapshot_id},
            Path(tempfile.mkdtemp(prefix="scan-")),
        )
        db["con"].execute(f"create table r2.{NAMESPACE}.after_incr as select * from {silver}")
        incr["observations"] = {
            "data_files": len(data_files),
            "delete_files": len(delete_files),
            "table_rows": observations.table_rows(table),
            "scan_vs_duckdb": diff(db["con"], f"read_parquet('{local[0]}')", f"r2.{NAMESPACE}.after_incr"),
        }
        scan = incr["observations"]["scan_vs_duckdb"]
        if scan[1] or scan[2] or incr["observations"]["table_rows"] != incr["rows"] or not delete_files:
            problems.append(f"incr: observations scan path {incr['observations']}")
        Path(local[0]).unlink(missing_ok=True)
        incr["changed_guards"] = {
            "too_many_deletes": changed.too_many_deletes(incr["state"]),
            "file_growth": changed.file_growth(
                {"files": incr["state"]["data_files"] + incr["state"]["delete_files"],
                 "base_files": full["state"]["data_files"] + full["state"]["delete_files"]}),
        }  # fmt: skip

        full2 = run("full2", {})
        full2["vs_incr"] = diff(db["con"], silver, f"r2.{NAMESPACE}.after_incr")
        if full2["vs_incr"][1] or full2["vs_incr"][2]:
            problems.append(f"full2: full refresh differs from the incremental table {full2['vs_incr']}")
        full2["grain_duplicates"] = (
            db["con"]
            .execute(f"select count(*) - count(distinct (entity, series_key, time_period)) from {silver}")
            .fetchone()[0]
        )
    except Exception as exc:
        import traceback

        problems.append(f"{type(exc).__name__}: {str(exc)[:500]}")
        report["traceback"] = traceback.format_exc()[-2500:]
    finally:
        with contextlib.suppress(Exception):
            db["con"].close()
        report["dropped"] = len(drop_namespace(cat))
        with contextlib.suppress(Exception):
            cat.load_namespace_properties(NAMESPACE)
            problems.append("namespace still exists after the cleanup")
    report["problems"] = problems
    (OUT / "unece_incremental_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    head = {k: v for k, v in report.items() if k not in ("steps", "traceback", "types")}
    if "traceback" in report:
        head["traceback"] = report["traceback"][-1200:]
    annotate("notice" if not problems else "error", "unece incremental trial: summary", head)
    for name, data in report["steps"].items():
        compact = dict(data)
        annotate("notice", f"unece incremental trial: {name}", compact)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
