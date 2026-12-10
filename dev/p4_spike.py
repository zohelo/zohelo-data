"""Dev spike of P4 PR 3 (#3665 choice 8): a subject fact as a dbt model with a no-op `gold_external` materialization.

Scratch only: one Iceberg table zz_dev_p4spike.fact_labour_market_annual (the subject-fact columns of choice 4,
partitioned by gold_block, written through ingestion.common.entity_tables.replace as warehouse/observations.py writes
per-block files), removed at the end with its objects. Nothing of the spike is committed outside dev/: the macro, the
model, its properties, a generic grain test and the generated semantic model are copied into warehouse/ at run time
(and removed again), so no shared-digest file on the branch changes.

Checks (each printed between `=== BEGIN <name>` and `=== END`, the verdict as annotations):
 1. dbt parse with the external model: node materialized gold_external, meta {grain, fact_type}; semantic_manifest.json
    holds the generated semantic model and a metric on it; MetricFlow's SemanticManifestValidator accepts the manifest.
 2. dbt build of the model (materialization + its tests) against the scratch table: success, tests pass, the table's
    snapshot, properties and files unchanged (writes nothing).
 3. Negative cases: a duplicate key in one more block fails the grain test (then the block is removed and it passes);
    a column declared but not in the table and a table that does not exist both fail the materialization.
 4. warehouse/catalog.py builds the catalogue entry (table, columns, tests, metric) from the artifacts.
 5. warehouse/changed.py: main's rule (the model gets "no build properties" / "table missing") and the PR 6 rule (models
    materialized gold_external in changed.EXTERNAL_MODELS) on the production catalogue: never selected, never recorded.
 6. ops/repo_check.py gold shape accepts the fact name and meta; full_rebuild's view of the model.

python -m dev.p4_spike [--local]   (--local: a local DuckDB file attached as `r2`, no R2; for the agent session)
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import yaml

ROOT = Path(__file__).resolve().parent.parent
WH = ROOT / "warehouse"
SPIKE = Path(__file__).resolve().parent / "p4_spike"
NS = "zz_dev_p4spike"
TABLE = "fact_labour_market_annual"
MODEL = "poc_fact_labour_market_annual"
MISSING_MODEL = "poc_fact_labour_market_monthly"  # a second external model whose table does not exist
INJECTED = {
    SPIKE / "gold_external.sql": WH / "macros" / "zz_p4_spike_gold_external.sql",
    SPIKE / f"{MODEL}.sql": WH / "models" / "gold" / f"{MODEL}.sql",
    SPIKE / "_p4_spike.yml": WH / "models" / "gold" / "_zz_p4_spike.yml",
    SPIKE / "gold_grain.sql": WH / "tests" / "generic" / "zz_p4_spike_gold_grain.sql",
}
SEMANTIC = WH / "semantic_models" / "zz_p4_spike.yml"
COLUMNS = [
    ("date_key", "DATE"),
    ("value", "DOUBLE"),
    ("unit_key", "VARCHAR"),
    ("observation_status_key", "VARCHAR"),
    ("series_key", "VARCHAR"),
    ("measure_key", "VARCHAR"),
    ("geography_key", "VARCHAR"),
    ("indicator_sk", "BIGINT"),
    ("geography_sk", "BIGINT"),
    ("breakdown_sk", "BIGINT"),
    ("source_sk", "BIGINT"),
    ("unit_sk", "BIGINT"),
    ("source_system", "VARCHAR"),
    ("block_id", "VARCHAR"),
    ("gold_block", "VARCHAR"),
    ("frequency", "VARCHAR"),
    ("period_label", "VARCHAR"),
    ("source_version", "VARCHAR"),
    ("raw_sha256", "VARCHAR"),
]
SK = "cast(cast(cast('0x' || substr(md5({}), 1, 16) as ubigint) as bit) as bigint)"  # poc_sk
NOTES: list[tuple[str, dict]] = []


def log(title: str, data) -> None:
    print(
        f"=== BEGIN {title}\n{json.dumps(data, default=str, indent=1, ensure_ascii=False)}\n=== END {title}", flush=True
    )


def note(title: str, data, level: str = "notice") -> None:
    log(title, data)
    text = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    print(f"::{level} title={title}::" + text.replace("%", "%25").replace("\n", "%0A"), flush=True)


# ---- the generated semantic model (choice 8: one semantic model per fact, generated) ----


def semantic_model(properties: dict, model: str, alias: str) -> dict:
    """The semantic model of one subject fact, from its properties: entities from the grain and the keys, the time
    dimension date_key, the categorical columns, and the three measures every fact semantic model of gold.yml has."""
    node = next(m for m in properties["models"] if m["name"] == model)
    columns = [c["name"] for c in node["columns"]]
    subject_frequency = alias.removeprefix("fact_")
    suffix = subject_frequency  # measure and entity names are unique per fact
    grain = node["config"]["meta"]["grain"]
    entities = [
        {"name": f"observation_{suffix}", "type": "primary", "expr": " || '|' || ".join(grain)},
        {"name": "series", "type": "foreign", "expr": "series_key"},
        {"name": "measure", "type": "foreign", "expr": "measure_key"},
        {"name": "geography", "type": "foreign", "expr": "geography_key"},
        {"name": "breakdown", "type": "foreign", "expr": "breakdown_sk"},
    ]
    categorical = [
        c
        for c in ("source_system", "geography_key", "observation_status_key", "unit_key", "gold_block")
        if c in columns
    ]
    return {
        "name": alias,
        "description": " ".join(node["description"].split()),
        "model": f"ref('{model}')",
        "defaults": {"agg_time_dimension": "period_start"},
        "entities": entities,
        "dimensions": [
            {"name": "period_start", "type": "time", "expr": "date_key", "type_params": {"time_granularity": "day"}}
        ]
        + [{"name": c, "type": "categorical"} for c in categorical],
        "measures": [
            {"name": f"value_sum_{suffix}", "agg": "sum", "expr": "value"},
            {"name": f"value_avg_{suffix}", "agg": "average", "expr": "value"},
            {"name": f"points_{suffix}", "agg": "count", "expr": "value"},
        ],
    }


def write_semantic() -> dict:
    properties = yaml.safe_load((SPIKE / "_p4_spike.yml").read_text(encoding="utf-8"))
    sm = semantic_model(properties, MODEL, TABLE)
    suffix = TABLE.removeprefix("fact_")
    metric = {
        "name": "zz_p4_spike_unemployment_rate",
        "label": "Spike: unemployment rate on the labour-market annual fact",
        "description": "Spike metric over the generated semantic model (dev only).",
        "type": "simple",
        "type_params": {"measure": f"value_avg_{suffix}"},
        "filter": "{{ Dimension('measure__kpi_keys') }} like '%|unemployment_rate|%'\n"
        "and {{ Dimension('series__is_total') }}\n"
        f"and {{{{ Dimension('observation_{suffix}__geography_key') }}}} <> '_X'\n",
    }
    text = "# Generated by dev/p4_spike.py (spike, not committed)\n" + yaml.safe_dump(
        {"semantic_models": [sm], "metrics": [metric]}, sort_keys=False, allow_unicode=True, width=120
    )
    SEMANTIC.write_text(text, encoding="utf-8")
    return sm


def inject() -> None:
    for source, target in INJECTED.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    write_semantic()


def remove_injected() -> None:
    for target in [*INJECTED.values(), SEMANTIC, WH / "models" / "gold" / f"{MISSING_MODEL}.sql"]:
        target.unlink(missing_ok=True)
    generic = WH / "tests" / "generic"
    if generic.exists() and not any(generic.iterdir()):
        generic.rmdir()


# ---- dbt ----


def dbt(args: list[str], profiles: str, target: str, variables: dict | None = None) -> tuple[int, str]:
    cmd = ["dbt", *args, "--profiles-dir", profiles, "--target", target, "--no-partial-parse"]
    if variables:
        cmd += ["--vars", json.dumps(variables)]
    (WH / "target" / "run_results.json").unlink(missing_ok=True)
    proc = subprocess.run(cmd, cwd=WH, capture_output=True, text=True, env={**os.environ, "DO_NOT_TRACK": "1"})
    out = proc.stdout + proc.stderr
    print(f"$ {' '.join(cmd)}\n{out[-6000:]}", flush=True)
    return proc.returncode, out


def run_results() -> list[dict]:
    if not (WH / "target" / "run_results.json").exists():
        return []
    data = json.loads((WH / "target" / "run_results.json").read_text())
    return [
        {
            "node": r["unique_id"].split(".", 2)[-1],
            "status": r["status"],
            "failures": r.get("failures"),
            "message": (r.get("message") or "")[:300],
        }
        for r in data["results"]
    ]


def manifest_checks() -> dict:
    from metricflow_semantic_interfaces.implementations.semantic_manifest import PydanticSemanticManifest
    from metricflow_semantic_interfaces.validations.semantic_manifest_validator import SemanticManifestValidator

    manifest = json.loads((WH / "target" / "manifest.json").read_text())
    node = manifest["nodes"][f"model.zohelo.{MODEL}"]
    semantic = json.loads((WH / "target" / "semantic_manifest.json").read_text())
    ours = [m for m in semantic["semantic_models"] if m["name"] == TABLE]
    parsed = PydanticSemanticManifest.parse_obj(semantic)
    results = SemanticManifestValidator().validate_semantic_manifest(parsed)
    tests = sorted(
        n["name"]
        for n in manifest["nodes"].values()
        if n["resource_type"] == "test" and f"model.zohelo.{MODEL}" in n["depends_on"]["nodes"]
    )
    return {
        "materialized": node["config"]["materialized"],
        "meta": node["config"].get("meta"),
        "relation": f"{node['database']}.{node['schema']}.{node['alias']}",
        "tests_on_model": tests,
        "semantic_models_total": len(semantic["semantic_models"]),
        "semantic_model_in_manifest": bool(ours),
        "semantic_model_node_relation": ours[0]["node_relation"] if ours else None,
        "semantic_model_measures": [m["name"] for m in ours[0]["measures"]] if ours else None,
        "metric_in_manifest": any(m["name"] == "zz_p4_spike_unemployment_rate" for m in semantic["metrics"]),
        "metricflow_validation (errors, warnings, future_errors)": [
            len(results.errors),
            len(results.warnings),
            len(results.future_errors),
        ],
        "metricflow_errors": [str(e)[:300] for e in results.errors[:5]],
    }


# ---- the scratch table ----

ROWS_SQL = """
with base as (
    select
        gb.gold_block,
        gb.source_system,
        gb.block_id,
        gb.measure_key,
        geo.geography_key,
        make_date(y, 1, 1) as date_key,
        cast(round(4 + (y % 7) * 0.3 + length(geo.geography_key) * 0.1, 1) as double) as value
    from (values
        ('rule:eurostat:LFSA_URGAN', 'eurostat', 'LFSA_URGAN', 'eurostat:LFSA_URGAN:PC:Y15-74@A'),
        ('curated:poc_build_bdl', 'gus_bdl', 'P1944', 'bdl_unemployment_rate')
    ) as gb (gold_block, source_system, block_id, measure_key)
    cross join (values ('PL'), ('DE'), ('TERC:14')) as geo (geography_key)
    cross join range(2015, 2025) as r (y)
)
select
    date_key,
    value,
    'PC' as unit_key,
    null::varchar as observation_status_key,
    measure_key || '|' || geography_key || '|{{}}' as series_key,
    measure_key,
    geography_key,
    {indicator} as indicator_sk,
    {geography} as geography_sk,
    {breakdown} as breakdown_sk,
    {source} as source_sk,
    {unit} as unit_sk,
    source_system,
    block_id,
    gold_block,
    'A' as frequency,
    cast(year(date_key) as varchar) as period_label,
    '2026-12-01' as source_version,
    'spike' as raw_sha256
from base
where gold_block = '{block}' {extra}
order by breakdown_sk, measure_key, geography_key, series_key, date_key
"""


def rows_sql(block: str, extra: str = "") -> str:
    return ROWS_SQL.format(
        indicator=SK.format("'indicator|' || measure_key"),
        geography=SK.format("'geography|' || geography_key"),
        breakdown=SK.format("'breakdown|' || source_system || '|' || source_system || ':' || block_id || '|'"),
        source=SK.format("'source|' || source_system"),
        unit=SK.format("'unit|PC'"),
        block=block,
        extra=extra,
    )


def write_block(con, cat, client, block: str, sql: str, tmp: Path) -> str:
    from ingestion.common.r2 import req

    path = tmp / f"{block.replace(':', '_')}.parquet"
    con.execute(f"copy ({sql}) to '{path}' (format parquet, compression zstd)")
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    key = f"{NS}/gold/{TABLE}/{block.replace(':', '_')}/{int(time.time() * 1000)}.parquet"
    client.upload_file(str(path), bucket, key)
    return f"s3://{bucket}/{key}"


def scratch_table(cat, client, tmp: Path) -> dict:
    import duckdb

    from ingestion.common import bronze_files as bf
    from ingestion.common import entity_tables as et

    table = bf.ensure_table(cat, (NS, TABLE), COLUMNS, "gold_block")
    con = duckdb.connect()
    wanted = {
        b: [write_block(con, cat, client, b, rows_sql(b), tmp)]
        for b in ("rule:eurostat:LFSA_URGAN", "curated:poc_build_bdl")
    }
    et.replace(cat, (NS, TABLE), "gold_block", wanted, ["gold_block"], "p4-spike")
    table = cat.load_table((NS, TABLE))
    return {
        "blocks": sorted(et.state(table, "gold_block")),
        "rows": int(table.current_snapshot().summary["total-records"]),
    }


def table_fingerprint(cat) -> dict:
    from ingestion.common import entity_tables as et

    table = cat.load_table((NS, TABLE))
    snap = table.current_snapshot()
    return {
        "snapshot_id": snap.snapshot_id if snap else None,
        "properties": dict(sorted(table.properties.items())),
        "files": sorted(p for v in et.state(table, "gold_block").values() for p in v["paths"]),
    }


def cleanup(cat, client) -> dict:
    from ingestion.common.r2 import req

    gone = {"tables": 0, "objects": 0}
    with contextlib.suppress(Exception):
        for t in cat.list_tables(NS):
            cat.drop_table(t)
            gone["tables"] += 1
    for _ in range(5):
        with contextlib.suppress(Exception):
            cat.drop_namespace(NS)
        if (NS,) not in cat.list_namespaces():
            break
        time.sleep(10)
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            gone["objects"] += len(keys)
    gone["namespace_left"] = (NS,) in cat.list_namespaces()
    return gone


# ---- local mode: a DuckDB file attached as r2 ----


def local_profiles(tmp: Path) -> str:
    db = tmp / "r2.duckdb"
    import duckdb

    con = duckdb.connect(str(db))
    con.execute(f"create schema if not exists {NS}")
    types = {"DATE": "date", "DOUBLE": "double", "VARCHAR": "varchar", "BIGINT": "bigint"}
    con.execute(f"create table {NS}.{TABLE} ({', '.join(f'{c} {types[t]}' for c, t in COLUMNS)})")
    for block in ("rule:eurostat:LFSA_URGAN", "curated:poc_build_bdl"):
        con.execute(f"insert into {NS}.{TABLE} {rows_sql(block)}")
    con.close()
    profiles = tmp / "profiles"
    profiles.mkdir()
    (profiles / "profiles.yml").write_text(
        yaml.safe_dump(
            {
                "zohelo": {
                    "target": "prod",
                    "outputs": {
                        "prod": {
                            "type": "duckdb",
                            "path": ":memory:",
                            "threads": 1,
                            "schema": "main",
                            "attach": [{"path": str(db), "alias": "r2"}],
                        }
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    return str(profiles)


def local_duplicate(tmp: Path, add: bool) -> None:
    import duckdb

    con = duckdb.connect(str(tmp / "r2.duckdb"))
    if add:
        con.execute(
            f"insert into {NS}.{TABLE} select * replace ('rule:zz:dup' as gold_block) from {NS}.{TABLE} "
            "where gold_block = 'rule:eurostat:LFSA_URGAN' and geography_key = 'PL' and year(date_key) = 2020"
        )
    else:
        con.execute(f"delete from {NS}.{TABLE} where gold_block = 'rule:zz:dup'")
    con.close()


# ---- main ----


def main() -> int:
    local = "--local" in sys.argv
    tmp = Path(tempfile.mkdtemp(prefix="p4spike"))
    verdict: dict = {}
    cat = client = None
    try:
        if local:
            profiles = local_profiles(tmp)
        else:
            from ingestion.common.r2 import catalog, s3

            cat, client = catalog(), s3()
            log("cleanup before", cleanup(cat, client))
            profiles = str(WH)
            log("scratch table", scratch_table(cat, client, tmp))
        variables = {"gold_schema": NS}
        inject()

        # 1. parse, semantic manifest, MetricFlow
        code, _ = dbt(["parse"], profiles, "prod", variables)
        parse = {"exit": code, **(manifest_checks() if code == 0 else {})}
        note("spike 1 parse and semantic manifest", parse)
        verdict["parse"] = code == 0 and parse.get("materialized") == "gold_external"
        verdict["semantic_manifest"] = (
            bool(parse.get("semantic_model_in_manifest"))
            and parse.get("metricflow_validation (errors, warnings, future_errors)", [1])[0] == 0
        )

        # 2. build: materialization + tests, writes nothing
        before = table_fingerprint(cat) if cat else None
        code, _ = dbt(["build", "--select", MODEL], profiles, "prod", variables)
        results = run_results()
        after = table_fingerprint(cat) if cat else None
        build = {
            "exit": code,
            "results": results,
            "table_unchanged (snapshot, properties, files)": (before == after) if cat else "local",
            "snapshot_id": before and before["snapshot_id"],
        }
        note("spike 2 build and tests", build)
        verdict["build"] = code == 0 and all(r["status"] in ("success", "pass") for r in results)
        verdict["writes_nothing"] = bool(cat is None or before == after)

        # 3. negative cases
        negative = {}
        if local:
            local_duplicate(tmp, True)
        else:
            import duckdb

            from ingestion.common import entity_tables as et

            dup = rows_sql("rule:eurostat:LFSA_URGAN", "and geography_key = 'PL' and year(date_key) = 2020")
            con = duckdb.connect()
            uri = write_block(
                con, cat, client, "rule:zz:dup", f"select * replace ('rule:zz:dup' as gold_block) from ({dup})", tmp
            )
            et.replace(cat, (NS, TABLE), "gold_block", {"rule:zz:dup": [uri]}, ["gold_block"], "p4-spike")
        code, _ = dbt(["test", "--select", MODEL], profiles, "prod", variables)
        negative["duplicate key: test exit, failing tests"] = [
            code,
            [(r["node"], r["status"], r["failures"]) for r in run_results() if r["status"] != "pass"],
        ]
        if local:
            local_duplicate(tmp, False)
        else:
            et.replace(cat, (NS, TABLE), "gold_block", {"rule:zz:dup": []}, ["gold_block"], "p4-spike")
        code, _ = dbt(["test", "--select", MODEL], profiles, "prod", variables)
        negative["duplicate removed: test exit"] = code
        # a declared column the table does not hold
        yml = INJECTED[SPIKE / "_p4_spike.yml"]
        original = yml.read_text(encoding="utf-8")
        yml.write_text(
            original.replace(
                "      - {name: raw_sha256, data_type: varchar}",
                "      - {name: raw_sha256, data_type: varchar}\n      - {name: bogus_column}",
            ),
            encoding="utf-8",
        )
        code, out = dbt(["run", "--select", MODEL], profiles, "prod", variables)
        negative["declared column missing: run exit, message"] = [
            code,
            next((ln.strip()[:300] for ln in out.splitlines() if "gold_external" in ln and "bogus" in ln), None),
        ]
        yml.write_text(original, encoding="utf-8")
        # a model whose table does not exist
        (WH / "models" / "gold" / f"{MISSING_MODEL}.sql").write_text(
            "{{ config(alias='fact_labour_market_monthly', materialized='gold_external', "
            "meta={'grain': ['series_key', 'date_key'], 'fact_type': 'periodic_snapshot'}) }}\nselect 1 as x\n",
            encoding="utf-8",
        )
        code, out = dbt(["run", "--select", MISSING_MODEL], profiles, "prod", variables)
        negative["table missing: run exit, message"] = [
            code,
            next((ln.strip()[:300] for ln in out.splitlines() if "does not exist" in ln), None),
        ]
        (WH / "models" / "gold" / f"{MISSING_MODEL}.sql").unlink()
        note("spike 3 negative cases", negative)
        verdict["tests_detect"] = (
            negative["duplicate key: test exit, failing tests"][0] != 0
            and negative["duplicate removed: test exit"] == 0
        )
        verdict["materialization_checks"] = all(
            negative[k][0] != 0 and negative[k][1]
            for k in ("declared column missing: run exit, message", "table missing: run exit, message")
        )

        # 4. catalogue (warehouse/catalog.py) from the artifacts of a clean parse
        dbt(["parse"], profiles, "prod", variables)
        from warehouse import catalog as wcat

        built = wcat.build()
        entry = next((t for t in built["tables"] if t["id"] == f"model.zohelo.{MODEL}"), None)
        semantic_entry = [m for m in built.get("metrics", []) if "zz_p4_spike" in json.dumps(m)]
        note(
            "spike 4 catalogue",
            {
                "table": entry and entry["table"],
                "columns": entry and len(entry["columns"]),
                "tests": entry and entry["tests"],
                "metric_entries": len(semantic_entry),
                "catalog_keys": sorted(built),
            },
        )
        verdict["catalogue"] = entry is not None

        # 5. changed.py
        from warehouse import changed

        manifest = json.loads((WH / "target" / "manifest.json").read_text())
        external = sorted(
            n["name"]
            for n in manifest["nodes"].values()
            if n.get("resource_type") == "model" and n.get("config", {}).get("materialized") == "gold_external"
        )
        graph = changed.models(manifest)
        uid = f"model.zohelo.{MODEL}"
        plan_info: dict = {
            "external_models": external,
            "fingerprint": graph[uid]["fingerprint"][:12],
            "namespace, table": [graph[uid]["namespace"], graph[uid]["table"]],
        }
        if cat is not None:
            main_plan = changed.plan(cat, manifest)
            plan_info["main rule: selected, reason"] = [MODEL in main_plan["select"], main_plan["reasons"].get(MODEL)]
            changed.EXTERNAL_MODELS = frozenset(external)
            pr6_plan = changed.plan(cat, manifest)
            plan_info["PR 6 rule: selected, reason"] = [MODEL in pr6_plan["select"], pr6_plan["reasons"].get(MODEL)]
            plan_info["PR 6 rule: models selected in all (main, PR 6)"] = [
                len(main_plan["select"]),
                len(pr6_plan["select"]),
            ]
            fake = [{"unique_id": uid, "status": "success"}]
            plan_info["record() on a successful build of it (recorded)"] = changed.record(cat, manifest, fake, 0)[
                "recorded"
            ]
            plan_info["table properties after record (no zohelo.* keys)"] = [
                k for k in cat.load_table((NS, TABLE)).properties if k.startswith("zohelo.")
            ]
            verdict["changed_py"] = (
                not pr6_plan["reasons"].get(MODEL) and not plan_info["table properties after record (no zohelo.* keys)"]
            )
        note("spike 5 changed.py", plan_info)

        # 6. repo_check rules on the tracked files plus the injected ones (the injected files are untracked, so a plain
        # `python -m ops.repo_check` would not see them)
        from ops import repo_check as rc

        files = rc.tracked() + [t.relative_to(ROOT) for t in INJECTED.values()]
        note(
            "spike 6 repo_check",
            {
                "gold_shape": rc.gold_shape(files),
                "full_rebuild (lines naming the model)": [p for p in rc.full_rebuild(files) if MODEL in p],
            },
        )
    except Exception as exc:  # report, clean up
        import traceback

        note(
            "spike error",
            {"error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()[-2500:]},
            "error",
        )
        verdict["error"] = str(exc)[:300]
    finally:
        remove_injected()
        if cat is not None:
            note("spike cleanup", cleanup(cat, client))
        shutil.rmtree(tmp, ignore_errors=True)
    go = all(
        verdict.get(k)
        for k in (
            "parse",
            "semantic_manifest",
            "build",
            "writes_nothing",
            "tests_detect",
            "materialization_checks",
            "catalogue",
        )
    ) and (local or verdict.get("changed_py"))
    note("spike verdict", {"GO": go, **verdict}, "notice" if go else "warning")
    return 0 if go else 1


if __name__ == "__main__":
    raise SystemExit(main())
