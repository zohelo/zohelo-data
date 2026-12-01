"""Dev trial for #2815 / D44: silver.faostat_observations incremental per entity (strategy silver_units).

Usage: python -m dev.faostat_incremental_trial

Production is read only. Everything is written to the scratch namespace zz_dev_faostat2815, dropped at the end
(also on failure). On the runner only (never committed): warehouse/models/bronze/faostat.yml points the source at a
scratch copy of bronze.faostat_observations and profiles.yml's target `trial` at the scratch namespace.

Steps (each a `dbt run --target trial --select faostat_observations`):
  full    no var changed_blocks: full refresh; compared with production silver.faostat_observations
  noop    changed_blocks = []: incremental run with no entity changed -> rows unchanged, no new snapshot
  revise  the scratch Bronze copy of land_use (RL) is replaced by a "new copy" (later ingested_at and source_version,
          other raw_sha256, Poland's values + 1, every 50th row dropped), as a Bronze load of a new file does
  incr    changed_blocks = []: incremental -> land_use replaced, emissions_totals exact; dbt test of the model;
          the gold.observations scan path exact against DuckDB's read
  full2   full refresh again: exact against the incremental table (the proof that incremental == full)

Output: $DEV_OUTPUT_DIR/faostat_incremental_trial.json and at most 7 annotations.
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
NAMESPACE = "zz_dev_faostat2815"
BRONZE = "bronze_faostat_observations"
MODEL = "faostat_observations"
REVISED = "land_use"
KEPT = "emissions_totals"
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
SOURCE_YML = ROOT / "warehouse/models/bronze/faostat.yml"
PROFILES = ROOT / "warehouse/profiles.yml"
GRAIN = "(entity, area_code, item_code, element_code, year, source_code)"
PROVENANCE = ("raw_sha256", "source_version", "ingested_at", "source_row_number")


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
    entry = "  - name: faostat_observations\n"
    assert "  schema: bronze\n" in text and entry in text
    text = text.replace("  schema: bronze\n", f"  schema: {NAMESPACE}\n", 1)
    text = text.replace(entry, f"{entry}    identifier: {BRONZE}\n")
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


def diff(con, left: str, right: str, where: str = "true", cols: str = "columns(*)::varchar") -> list[int]:
    """[rows left, only in left, only in right], the given columns compared as text."""
    a = f"(select {cols} from {left} where {where})"
    b = f"(select {cols} from {right} where {where})"
    return list(
        con.execute(
            f"select (select count(*) from {left} where {where}), "
            f"(select count(*) from ({a} except all {b})), (select count(*) from ({b} except all {a}))"
        ).fetchone()
    )


def per_entity(con, table: str) -> dict:
    return {e: [n, str(at), v] for e, n, at, v in con.execute(
        f"select entity, count(*), max(ingested_at), max(source_version) from {table} group by 1 order by 1"
    ).fetchall()}  # fmt: skip


def poland(con, table: str) -> list:
    """Poland (M49 616): the KPI series of each domain, newest three non-projected years."""
    rows = con.execute(
        f"select entity, item, element, year, value, unit, flag from {table} where area_code_m49 = '616' and ("
        "(entity = 'emissions_totals' and item = 'All sectors without LULUCF' and element like 'Emissions (CO2eq) (AR5)%')"
        " or (entity = 'land_use' and item = 'Land area' and element = 'Area')) and not is_projection "
        "order by entity, element, year desc"
    ).fetchall()
    seen: dict = {}
    out = []
    for r in rows:
        key = (r[0], r[2])
        if seen.get(key, 0) < 3:
            seen[key] = seen.get(key, 0) + 1
            out.append(list(map(str, r)))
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
    prod = "r2.silver.faostat_observations"
    values = "columns(lambda c: c not in " + str(PROVENANCE) + ")::varchar"
    try:
        report["leftover_dropped"] = drop_namespace(cat)
        redirect()
        con = db["con"]
        con.execute(f"create schema r2.{NAMESPACE}")
        con.execute(f"create table r2.{NAMESPACE}.{BRONZE} as select * from r2.bronze.faostat_observations")
        report["bronze"] = per_entity(con, f"r2.{NAMESPACE}.{BRONZE}")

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
        full["entities"] = per_entity(db["con"], silver)
        full["production_entities"] = per_entity(db["con"], prod)
        full["vs_production"] = diff(db["con"], silver, prod)
        # production Silver was built from the Bronze of its last build: an entity with a newer Bronze copy since
        # then differs in its provenance columns; the value columns are compared without them
        full["vs_production_values"] = diff(db["con"], silver, prod, cols=values)
        if any(full["vs_production_values"][1:]):
            problems.append(f"full: value columns differ from production {full['vs_production_values']}")
        full["poland_production"] = poland(db["con"], prod)
        full["poland"] = poland(db["con"], silver)
        db["con"].execute(f"create table r2.{NAMESPACE}.after_full as select * from {silver}")
        report["types"] = {f.name: str(f.field_type) for f in cat.load_table((NAMESPACE, MODEL)).schema().fields}
        report["production_types"] = {
            f.name: str(f.field_type) for f in cat.load_table(("silver", MODEL)).schema().fields
        }
        if report["types"] != report["production_types"]:
            problems.append("full: column types differ from production Silver")

        noop = run("noop", {"changed_blocks": []})
        noop["vs_full"] = diff(db["con"], silver, f"r2.{NAMESPACE}.after_full")
        noop["same_snapshot"] = noop["state"]["snapshot_id"] == full["state"]["snapshot_id"]
        if noop["vs_full"][1] or noop["vs_full"][2]:
            problems.append(f"noop: table changed {noop['vs_full']}")

        bronze = f"r2.{NAMESPACE}.{BRONZE}"
        db["con"].execute(
            f"create table r2.{NAMESPACE}.revised as select * replace ("
            "ingested_at + interval 1 day as ingested_at, source_version || '~dev' as source_version, "
            "'dev2815' || raw_sha256 as raw_sha256, "
            "case when ltrim(area_code_m49, '''') = '616' and try_cast(value as double) is not null "
            "then cast(try_cast(value as double) + 1 as varchar) else value end as value) "
            f"from {bronze} where entity = ? and source_row_number % 50 <> 0",
            [REVISED],
        )
        db["con"].execute("begin transaction")
        db["con"].execute(f"delete from {bronze} where entity = ?", [REVISED])
        db["con"].execute(f"insert into {bronze} select * from r2.{NAMESPACE}.revised")
        db["con"].execute("commit")
        report["revise"] = {"rows": db["con"].execute(
            f"select count(*) from {bronze} where entity = ?", [REVISED]).fetchone()[0]}  # fmt: skip

        incr = run("incr", {"changed_blocks": []})
        incr["test"] = dbt("test", {"changed_blocks": []}, "incr")
        if incr["test"]["exit"]:
            problems.append(f"incr: dbt test exit {incr['test']['exit']}")
        incr["entities"] = per_entity(db["con"], silver)
        incr["kept_vs_full"] = diff(db["con"], silver, f"r2.{NAMESPACE}.after_full", f"entity = '{KEPT}'")
        if incr["kept_vs_full"][1] or incr["kept_vs_full"][2]:
            problems.append(f"incr: {KEPT} changed {incr['kept_vs_full']}")
        incr["revised_vs_full"] = diff(db["con"], silver, f"r2.{NAMESPACE}.after_full", f"entity = '{REVISED}'")
        if incr["revised_vs_full"][2] != full["entities"][REVISED][0] or incr["revised_vs_full"][0] != report[
            "revise"
        ]["rows"]:
            problems.append(f"incr: {REVISED} not replaced whole {incr['revised_vs_full']}")
        incr["poland"] = poland(db["con"], silver)
        added = incr["state"]["position_deletes"] - noop["state"]["position_deletes"]
        incr["position_deletes_added"] = added
        if added != full["entities"][REVISED][0]:
            problems.append(f"incr: {added} position deletes, expected {REVISED}'s {full['entities'][REVISED][0]}")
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
            db["con"].execute(f"select count(*) - count(distinct {GRAIN}) from {silver}").fetchone()[0]
        )
        if full2["grain_duplicates"]:
            problems.append(f"full2: {full2['grain_duplicates']} grain duplicates")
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
    (OUT / "faostat_incremental_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    head = {k: v for k, v in report.items() if k not in ("steps", "traceback", "types", "production_types")}
    if "traceback" in report:
        head["traceback"] = report["traceback"][-1200:]
    annotate("notice" if not problems else "error", "faostat incremental trial: summary", head)
    for name, data in report["steps"].items():
        annotate("notice", f"faostat incremental trial: {name}", dict(data))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
