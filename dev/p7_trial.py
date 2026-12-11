"""P4 PR 7 Dev trial (#3691, deliverable #3665): retire the five frequency facts, read-only. Deleted before merge.

Reads production read-only; writes only the object prefixes zz_dev_p7old/ and zz_dev_p7new/ (removed at the end, also
on failure). Every S3 write goes through a guard that refuses any key outside those prefixes; the topics step
(production keys) is a no-op. dbt runs with the catalogue attached READ_ONLY and only compiles.

1. dbt parse with the models removed: nodes that ref a poc_fact_* model (none), semantic manifest (MetricFlow
   validator).
2. changed.py plan on production with this branch: what the first scheduled build after the merge rebuilds.
3. The re-pointed data tests: main's SQL over the five old facts (dev/p7_old_tests, refs replaced by the tables)
   against the branch's SQL over the build stages; result rows each side and the differences. Plus the basis: the old
   facts' rows against the branch's build-stage rows (series_key, date_key, value, status, provenance).
4. The GUS rows of frequency X: blocks, measures, periods, KPIs (bridge_kpi_measure, kpi status, kpi_v2_map).
5. Sizes of the five tables (Iceberg metadata).
6. kpi.rows(): main's warehouse/kpi.py against the branch's.
7. gold.publish (v1 and v2) into scratch twice, main's catalog.manifest_object and the branch's; old vs new, then new
   vs the live production files.

python -m dev.p7_trial [--skip publish,kpi,...]
"""

from __future__ import annotations

import functools
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
WH = ROOT / "warehouse"
DEV = ROOT / "dev"
SCRATCH = ("zz_dev_p7old/", "zz_dev_p7new/")
VOLATILE = {"generated_at", "next_at", "checked_at", "next_run_at", "due_at", "age_hours"}
OLD_FACTS = ("fact_annual", "fact_semiannual", "fact_quarterly", "fact_monthly", "fact_daily")
PAIRS = (
    "fact_grain",
    "fact_grain_semiannual",
    "kpi_value_range",
    "kpi_geography_unmatched",
    "dim_series_measure_frequencies",
    "fact_keys",
)
NO_CREATE_SCHEMA = WH / "macros" / "zz_p7_trial_no_create_schema.sql"


def note(title: str, data, level: str = "notice") -> None:
    text = json.dumps(data, separators=(",", ":"), default=str, ensure_ascii=False)
    print(f"=== {title}\n{text}", flush=True)
    for i in range(0, max(len(text), 1), 3800):
        chunk = text[i : i + 3800].replace("%", "%25").replace("\n", "%0A")
        print(f"::{level} title={title}{'' if i == 0 else f' ({i // 3800 + 1})'}::{chunk}", flush=True)


# ---- the write guard ----


class Guarded:
    """An S3 client whose writes are refused outside the scratch prefixes."""

    def __init__(self, client):
        self._client = client

    def _check(self, key: str) -> None:
        if not str(key).startswith(SCRATCH):
            raise PermissionError(f"trial guard: write to {key} refused (scratch prefixes only)")

    def put_object(self, **kw):
        self._check(kw["Key"])
        return self._client.put_object(**kw)

    def delete_object(self, **kw):
        self._check(kw["Key"])
        return self._client.delete_object(**kw)

    def delete_objects(self, **kw):
        for item in kw["Delete"]["Objects"]:
            self._check(item["Key"])
        return self._client.delete_objects(**kw)

    def copy_object(self, **kw):
        self._check(kw["Key"])
        return self._client.copy_object(**kw)

    def upload_file(self, *a, **kw):
        raise PermissionError("trial guard: upload_file refused")

    def __getattr__(self, name):
        return getattr(self._client, name)


def install_guard() -> None:
    from ingestion.common import r2

    original = r2.s3

    @functools.wraps(original)
    def guarded(*a, **kw):
        return Guarded(original(*a, **kw))

    r2.s3 = guarded


def raw_client():
    from ingestion.common import r2

    client = r2.s3()
    return client._client if isinstance(client, Guarded) else client


# ---- dbt ----


def read_only_profiles() -> str:
    import yaml

    spec = yaml.safe_load((WH / "profiles.yml").read_text())
    for attachment in spec["zohelo"]["outputs"]["prod"]["attach"]:
        attachment["read_only"] = True
    folder = Path("/tmp/p7_profiles")
    folder.mkdir(exist_ok=True)
    (folder / "profiles.yml").write_text(yaml.safe_dump(spec, sort_keys=False))
    return str(folder)


def dbt(args: list[str], profiles: str | None = None) -> tuple[int, str]:
    cmd = ["dbt", *args, "--profiles-dir", profiles or str(WH), "--target", "prod", "--no-partial-parse"]
    proc = subprocess.run(cmd, cwd=WH, capture_output=True, text=True, env={**os.environ, "DO_NOT_TRACK": "1"})
    out = proc.stdout + proc.stderr
    print(f"$ {' '.join(cmd)}\n{out[-5000:]}", flush=True)
    return proc.returncode, out


def connect():
    from ops import gold_keys

    con = gold_keys.connect()
    con.execute("SET memory_limit = '10GB'")
    con.execute(f"SET temp_directory = '{os.environ['DUCKDB_TEMP_DIRECTORY']}'")
    return con


# ---- 1. parse ----


def parse_check() -> dict:
    from metricflow_semantic_interfaces.implementations.semantic_manifest import PydanticSemanticManifest
    from metricflow_semantic_interfaces.validations.semantic_manifest_validator import SemanticManifestValidator

    code, _ = dbt(["parse"])
    meta = json.loads((WH / "target" / "manifest.json").read_text())
    reads = sorted(
        uid
        for uid, node in meta["nodes"].items()
        if any(p.startswith("model.zohelo.poc_fact_") for p in node.get("depends_on", {}).get("nodes", []))
    )
    left = sorted(uid for uid in meta["nodes"] if ".poc_fact_" in uid)
    semantic = json.loads((WH / "target" / "semantic_manifest.json").read_text())
    result = SemanticManifestValidator().validate_semantic_manifest(PydanticSemanticManifest.parse_obj(semantic))
    kinds: dict[str, int] = {}
    for node in meta["nodes"].values():
        kinds[node["resource_type"]] = kinds.get(node["resource_type"], 0) + 1
    return {
        "parse_exit": code,
        "nodes": kinds,
        "poc_fact_nodes": left,
        "nodes_reading_poc_fact": reads,
        "semantic_models": len(semantic["semantic_models"]),
        "metrics": len(semantic["metrics"]),
        "errors_warnings_future": [len(result.errors), len(result.warnings), len(result.future_errors)],
    }


# ---- 2. changed.py plan ----


def plan_check(cat) -> dict:
    from warehouse import changed

    meta = changed.manifest("prod")
    graph = changed.models(meta)
    t0 = time.time()
    plan = changed.plan(cat, meta)
    kinds: dict[str, int] = {}
    for reason in plan["reasons"].values():
        kinds[reason.split(":")[0]] = kinds.get(reason.split(":")[0], 0) + 1
    return {
        "plan_seconds": round(time.time() - t0),
        "models": len(graph),
        "selected": len(plan["select"]),
        "why": kinds,
        "reasons": dict(list(plan["reasons"].items())[:60]),
        "code_changed": sorted(n for n, r in plan["reasons"].items() if r.startswith("code changed")),
        "full_refresh": plan["full_refresh"],
        "changed_blocks": plan.get("changed_blocks"),
        "empty_blocks": plan.get("empty_blocks"),
        "waiting": plan["waiting"],
        "stalled": plan["stalled"],
    }


# ---- 3. the tests, old against new ----


def compile_tests(waiting: list[str]) -> dict[str, str]:
    """Compile the branch's tests, main's (refs replaced) and the trial's queries; name -> compiled SQL."""
    copied = []
    for folder in ("p7_old_tests", "p7_new_tests"):
        for path in sorted((DEV / folder).glob("*.sql")):
            target = WH / "tests" / path.name
            shutil.copy(path, target)
            copied.append(target)
    names = [*PAIRS, *(p.stem for p in copied)]
    NO_CREATE_SCHEMA.write_text("{% macro duckdb__create_schema(relation) -%}{%- endmacro %}\n")
    try:
        code, out = dbt(
            ["compile", "--select", *names, "--vars", json.dumps({"waiting_blocks": waiting})], read_only_profiles()
        )
    finally:
        NO_CREATE_SCHEMA.unlink(missing_ok=True)
        for path in copied:
            path.unlink(missing_ok=True)
    if code:
        raise RuntimeError(f"dbt compile failed: {out[-1500:]}")
    compiled = WH / "target" / "compiled" / "zohelo" / "tests"
    return {name: (compiled / f"{name}.sql").read_text() for name in names}


def run_sql(con, sql: str) -> tuple[pa.Table, float]:
    t0 = time.time()
    table = con.execute(sql).to_arrow_table()
    return table, round(time.time() - t0, 1)


def rows_of(table: pa.Table) -> list[tuple]:
    return sorted(tuple(json.dumps(r[c], default=str) for c in table.column_names) for r in table.to_pylist())


def tests_check(waiting: list[str]) -> dict:
    sqls = compile_tests(waiting)
    con = connect()
    out: dict = {}
    try:
        for name in PAIRS:
            old_sql, new_sql = sqls[f"zz_p7old_{name}"], sqls[name]
            if "poc_fact" in new_sql or '"fact_annual"' in new_sql:
                out[name] = {"error": "the branch's test still reads an old fact"}
                continue
            old, t_old = run_sql(con, old_sql)
            new, t_new = run_sql(con, new_sql)
            ro, rn = set(rows_of(old)), set(rows_of(new))
            entry = {
                "rows_old_new": [old.num_rows, new.num_rows],
                "seconds_old_new": [t_old, t_new],
                "same": ro == rn and old.column_names == new.column_names,
                "only_old": len(ro - rn),
                "only_new": len(rn - ro),
                "sample_old": sorted(ro - rn)[:3],
                "sample_new": sorted(rn - ro)[:3],
            }
            con.register("new", new)
            if name == "fact_keys" and new.num_rows:
                entry["new_by_fault"] = con.execute(
                    "select fault, gold_block, count(*) from new group by all order by 3 desc limit 15"
                ).fetchall()
            if name == "kpi_value_range" and new.num_rows:
                entry["new_by_measure"] = con.execute(
                    "select concept_key, source_system, measure_key, count(*), min(value), max(value), "
                    "any_value(value_min), any_value(value_max) from new group by all order by 4 desc limit 10"
                ).fetchall()
            out[name] = entry
            note(f"p7 test {name}", entry)
        # the basis: the old facts' rows against the build stages' (the rows facts.py writes as curated: blocks)
        cols = (
            "series_key, measure_key, geography_key, cast(date_key as date) as date_key, frequency, "
            "cast(value as double) as value, observation_status_key, source_system, block_id, period_label, gold_block"
        )
        old_union = " union all ".join(f'select {cols} from "r2"."gold"."{t}"' for t in OLD_FACTS)
        t0 = time.time()
        con.execute(f"create temp table old_rows as {old_union}").fetchall()
        con.execute(f"create temp table new_rows as {sqls['zz_p7_basis']}").fetchall()
        counts = con.execute(
            "select (select count(*) from old_rows), (select count(*) from new_rows), "
            "(select count(*) from (select * from old_rows except all select * from new_rows)), "
            "(select count(*) from (select * from new_rows except all select * from old_rows))"
        ).fetchone()
        by_frequency = con.execute(
            "select frequency, count(*) filter (where src = 'old'), count(*) filter (where src = 'new') from ("
            "select frequency, 'old' as src from old_rows union all select frequency, 'new' from new_rows) "
            "group by 1 order by 1"
        ).fetchall()
        differ_blocks = con.execute(
            "select gold_block, count(*) from ((select * from old_rows except all select * from new_rows) union all "
            "(select * from new_rows except all select * from old_rows)) group by 1 order by 2 desc limit 15"
        ).fetchall()
        keys = con.execute(
            "select count(*) from (select series_key, date_key from old_rows except select series_key, date_key "
            "from new_rows)"
        ).fetchone()[0]
        out["basis"] = {
            "rows_old_new_onlyold_onlynew": list(counts),
            "by_frequency_old_new": by_frequency,
            "differ_by_block": differ_blocks,
            "old_keys_missing_new": keys,
            "seconds": round(time.time() - t0, 1),
        }
        note("p7 basis old facts vs build stages", out["basis"])
        # the X rows
        x, _ = run_sql(con, sqls["zz_p7_x_rows"])
        con.register("x_rows", x)
        out["x_rows"] = x_rows(con)
    finally:
        con.close()
    return out


def x_rows(con) -> dict:
    total = con.execute("select count(*), count(distinct measure_key) from x_rows").fetchone()
    by_block = con.execute(
        "select source_system, block_id, count(*), count(distinct measure_key), "
        "(list(distinct period_label order by period_label))[1:4] from x_rows group by all order by 3 desc limit 25"
    ).fetchall()
    periods = con.execute("select period_label, count(*) from x_rows group by 1 order by 2 desc limit 15").fetchall()
    kpis = con.execute(
        "select b.kpi_key, k.status, x.source_system, count(*) as rows, count(distinct x.measure_key) as measures, "
        "(list(distinct x.measure_key order by x.measure_key))[1:3] "
        "from x_rows as x join r2.gold.bridge_kpi_measure as b using (measure_key) "
        "left join r2.gold.kpi as k on b.kpi_key = k.kpi_key group by all order by rows desc limit 30"
    ).fetchall()
    in_bridge = con.execute(
        "select count(*), count(distinct measure_key) from x_rows "
        "where measure_key in (select measure_key from r2.gold.bridge_kpi_measure)"
    ).fetchone()
    v2 = con.execute(
        "select m.v2_key, m.concept_key, m.source_key, m.status, m.frequency_available from r2.gold.kpi_v2_map as m "
        "where m.concept_key in (select b.kpi_key from x_rows join r2.gold.bridge_kpi_measure as b using "
        "(measure_key)) order by 1 limit 30"
    ).fetchall()
    # do the X measures have rows in a placed frequency too (published through another period)?
    placed = con.execute(
        "select count(distinct x.measure_key) from x_rows as x where x.measure_key in "
        "(select measure_key from new_rows)"
    ).fetchone()[0]
    months = (
        "case regexp_extract(period_label, '([^ ]+) [0-9]{4}$', 1) when 'marzec' then 3 when 'czerwiec' then 6 "
        "when 'wrzesień' then 9 when 'grudzień' then 12 end"
    )
    dbw = con.execute(
        "with x as (select *, make_date(cast(regexp_extract(period_label, '([0-9]{4})$', 1) as int), "
        f"{months}, 1) as d from x_rows where source_system = 'gus_dbw') "
        "select count(*), count(x.d), count(n.value), count(*) filter (where n.value = x.value), "
        "count(*) filter (where n.value is not null and n.value <> x.value), "
        "(list(distinct x.geography_key))[1:5], count(distinct x.geography_key) "
        "from x left join new_rows as n on n.series_key = x.series_key and n.date_key = x.d and n.frequency = 'M'"
    ).fetchone()
    dbw_months = con.execute(
        "select frequency, count(*), count(distinct date_key), min(date_key), max(date_key), "
        "(list(distinct period_label))[1:3] from new_rows where measure_key in "
        "(select measure_key from x_rows where source_system = 'gus_dbw') group by 1"
    ).fetchall()
    bdl = con.execute(
        "select x.measure_key, count(*), (list(distinct x.period_label order by x.period_label))[1:2], "
        "(select list(distinct n.frequency || ':' || n.period_label)[1:6] from new_rows as n "
        "where n.measure_key = x.measure_key), "
        "(select count(*) from new_rows as n where n.measure_key = x.measure_key) "
        "from x_rows as x where x.source_system = 'gus_bdl' group by x.measure_key order by 1"
    ).fetchall()
    return {
        "dbw_x_as_month_rows_placed_matched_samevalue_othervalue_geos": list(dbw),
        "dbw_measure_placed_rows": dbw_months,
        "bdl_measures": bdl,
        "rows_measures": list(total),
        "by_block": by_block,
        "periods": periods,
        "rows_measures_in_bridge": list(in_bridge),
        "kpis": kpis,
        "kpi_v2_map": v2,
        "measures_also_placed": placed,
    }


# ---- 5. sizes ----


def sizes(cat) -> dict:
    out = {}
    for name in OLD_FACTS:
        try:
            table = cat.load_table(("gold", name))
        except Exception as exc:
            out[name] = f"{type(exc).__name__}"
            continue
        snap = table.metadata.current_snapshot()
        summary = snap.summary.additional_properties if snap and snap.summary else {}
        out[name] = {
            k: summary.get(k)
            for k in (
                "total-records",
                "total-data-files",
                "total-delete-files",
                "total-files-size",
                "total-position-deletes",
            )
        } | {"snapshots": len(table.metadata.snapshots), "location": table.metadata.location}
    return out


# ---- 6. kpi.rows old vs new ----


def kpi_compare(cat) -> dict:
    from dev import p7_main_kpi as old
    from warehouse import kpi as new

    old.PROJECT = WH  # main's copy lives in dev/; its macro paths are relative to warehouse/
    concepts = new.defined()
    out = {"concepts": len(concepts)}
    t0 = time.time()
    r_old = old.read(cat, "gold", concepts, waits=(30, 60))
    r_new = new.read(cat, "gold", concepts, waits=(30, 60))
    out["read_s"] = round(time.time() - t0, 1)
    if r_old["inputs"] is None or r_new["inputs"] is None:
        return {**out, "error": "inputs lost"}
    a, b = old.rows(r_old["inputs"], concepts), new.rows(r_new["inputs"], concepts)
    differ, total = [], [0, 0]
    for key in sorted(concepts):
        total[0] += a[key].num_rows
        total[1] += b[key].num_rows
        if a[key].schema != b[key].schema or not a[key].equals(b[key]):
            differ.append(key)
    out.update({"rows_old_new": total, "kpis_differ": differ[:20], "kpis_identical": len(concepts) - len(differ)})
    return out


# ---- 7. published files ----


def run_publish(label: str, use_old: bool) -> dict:
    from dev import p7_main_catalog
    from warehouse import catalog, publish, publish_v2

    prefix = f"zz_dev_p7{label}/"
    v1, v2 = prefix + "v1/", prefix + "v2/"
    branch_object = getattr(catalog, "_p7_branch_object", catalog.manifest_object)
    catalog._p7_branch_object = branch_object
    catalog.manifest_object = p7_main_catalog.manifest_object if use_old else branch_object
    publish.PREFIX = v1
    publish_v2.V2_PREFIX = v2
    original_write = getattr(publish_v2, "_p7_original_write", publish_v2.write)
    publish_v2._p7_original_write = original_write
    publish_v2.write = functools.partial(original_write, prefix=v2)
    publish.topics = lambda *a, **k: {"skipped": "trial"}
    t0 = time.time()
    try:
        result = publish.main(prefix=v1)
    finally:
        catalog.manifest_object = branch_object
    return {
        "seconds": round(time.time() - t0),
        "written": len(result.get("written") or {}),
        "missing": result.get("missing"),
        "kpi_inputs": {k: v for k, v in (result.get("kpi_inputs") or {}).items() if k != "snapshots"},
        "v2_kpis": len((result.get("v2") or {}).get("kpis") or []),
        "deferred": result.get("deferred") or result.get("lost"),
    }


def listing(client, prefix: str) -> dict[str, str]:
    from ingestion.common.r2 import req

    out = {}
    for page in client.get_paginator("list_objects_v2").paginate(
        Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Prefix=prefix
    ):
        for item in page.get("Contents", []):
            out[item["Key"][len(prefix) :]] = item["ETag"]
    return out


def body(client, key: str) -> bytes:
    from ingestion.common.r2 import req

    return client.get_object(Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key=key)["Body"].read()


def strip(doc):
    if isinstance(doc, dict):
        return {k: strip(v) for k, v in doc.items() if k not in VOLATILE}
    if isinstance(doc, list):
        return [strip(v) for v in doc]
    return doc


def json_diff(a, b, path: str) -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += json_diff(a.get(k), b.get(k), f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        out = []
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            out += json_diff(x, y, f"{path}[{i}]")
        return out
    if a == b:
        return []
    return [f"{path}: {json.dumps(a, default=str)[:80]} vs {json.dumps(b, default=str)[:80]}"]


def same(client, key_a: str, key_b: str) -> tuple[bool, str]:
    a, b = body(client, key_a), body(client, key_b)
    if a == b:
        return True, "bytes"
    if key_a.endswith(".parquet"):
        ta, tb = pq.read_table(io.BytesIO(a)), pq.read_table(io.BytesIO(b))
        if ta.schema != tb.schema:
            return False, f"schema {ta.schema.names} vs {tb.schema.names}"
        ra, rb = rows_of(ta), rows_of(tb)
        if ra == rb:
            return True, "rows"
        sa, sb = set(ra), set(rb)
        return False, f"rows {ta.num_rows} vs {tb.num_rows}; only first {len(sa - sb)}, only second {len(sb - sa)}"
    if key_a.endswith(".json"):
        try:
            da, db = strip(json.loads(a)), strip(json.loads(b))
        except ValueError:
            return False, "not JSON"
        if da == db:
            return True, "json"
        paths = json_diff(da, db, "$")
        return False, f"{len(paths)} paths differ: {paths[:8]}"
    if key_a.endswith(".ics"):
        la = [x for x in a.decode().splitlines() if not x.startswith("DTSTAMP:")]
        lb = [x for x in b.decode().splitlines() if not x.startswith("DTSTAMP:")]
        return (la == lb), "ics without DTSTAMP"
    return False, f"bytes {len(a)} vs {len(b)}"


def compare_prefixes(client, first: str, second: str, apart: tuple[str, ...]) -> dict:
    a, b = listing(client, first), listing(client, second)
    differ, ok, how = {}, 0, {}
    for name in sorted(set(a) & set(b)):
        if name.startswith("review/"):
            continue
        equal, why = same(client, first + name, second + name)
        if equal:
            ok += 1
            how[why] = how.get(why, 0) + 1
        else:
            differ[name] = why
    return {
        "first": first,
        "second": second,
        "objects": [len(a), len(b)],
        "same": ok,
        "same_by": how,
        "differ_count": len([n for n in differ if not n.startswith(apart)]),
        "differ": {n: w for n, w in differ.items() if not n.startswith(apart)},
        "differ_apart": {n: w for n, w in differ.items() if n.startswith(apart)},
        "only_first": sorted(set(a) - set(b))[:20],
        "only_second": sorted(set(b) - set(a))[:20],
    }


def manifest_tables(client, prefix: str) -> list:
    doc = json.loads(body(client, prefix + "manifest.json"))
    return [[m["kpi_key"], m["table"]] for m in doc["metrics"]]


def drop_scratch(client) -> dict:
    from ingestion.common.r2 import req

    removed = 0
    for prefix in SCRATCH:
        for page in client.get_paginator("list_objects_v2").paginate(
            Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Prefix=prefix
        ):
            keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if keys:
                client.delete_objects(
                    Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Delete={"Objects": keys, "Quiet": True}
                )
                removed += len(keys)
    left = sum(len(listing(client, p)) for p in SCRATCH)
    return {"removed": removed, "left": left}


def guarded(status: list[int], title: str, step):
    try:
        result = step()
        note(title, result)
        return result
    except Exception as exc:
        import traceback

        status[0] = 1
        note(
            title + " crashed",
            {"error": f"{type(exc).__name__}: {exc}"[:1500], "tb": traceback.format_exc()[-2500:]},
            "error",
        )
        return None


def main(argv: list[str]) -> int:
    skip = set(argv[argv.index("--skip") + 1].split(",")) if "--skip" in argv else set()
    tmp = "/mnt/duckdb_tmp"
    subprocess.run(["sudo", "mkdir", "-p", tmp], check=False)
    subprocess.run(["sudo", "chown", str(os.getuid()), tmp], check=False)
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp if Path(tmp).is_dir() and os.access(tmp, os.W_OK) else "/tmp/duckdb_tmp"
    install_guard()
    from ingestion.common.r2 import catalog

    cat = catalog()
    status = [0]
    try:
        note("p7 leftover scratch", drop_scratch(raw_client()))
        guarded(status, "p7 parse", parse_check)
        waiting: list[str] = []
        if "plan" not in skip:
            result = guarded(status, "p7 changed plan", lambda: plan_check(cat))
            waiting = list((result or {}).get("empty_blocks") or [])
        guarded(status, "p7 old fact sizes", lambda: sizes(cat))
        if "tests" not in skip:
            guarded(status, "p7 tests old vs new", lambda: tests_check(waiting))
        if "kpi" not in skip:
            guarded(status, "p7 kpi rows main vs branch", lambda: kpi_compare(cat))
        if "publish" not in skip:
            guarded(status, "p7 publish old (main's manifest_object)", lambda: run_publish("old", use_old=True))
            guarded(status, "p7 publish new (branch)", lambda: run_publish("new", use_old=False))
            client = raw_client()
            apart = ("status.json", "latest.json", "briefs.json")
            guarded(
                status,
                "p7 manifest tables",
                lambda: {
                    "old": manifest_tables(client, "zz_dev_p7old/v1/"),
                    "new": manifest_tables(client, "zz_dev_p7new/v1/"),
                    "production": manifest_tables(client, "06_published/v1/"),
                },
            )
            for label, a, b, ap in (
                ("v1 old vs new", "zz_dev_p7old/v1/", "zz_dev_p7new/v1/", ("status.json",)),
                ("v2 old vs new", "zz_dev_p7old/v2/", "zz_dev_p7new/v2/", ("status.json",)),
                ("v1 production vs new", "06_published/v1/", "zz_dev_p7new/v1/", ("status.json",)),
                ("v2 production vs new", "06_published/v2/", "zz_dev_p7new/v2/", apart),
            ):
                guarded(status, f"p7 published {label}", lambda a=a, b=b, ap=ap: compare_prefixes(client, a, b, ap))
            guarded(
                status,
                "p7 production v1 generated_at",
                lambda: {
                    "generated_at": json.loads(body(client, "06_published/v1/catalog/catalog.json")).get("generated_at")
                },
            )
    finally:
        note("p7 scratch dropped", drop_scratch(raw_client()))
        shutil.rmtree("/tmp/p7_profiles", ignore_errors=True)
    return status[0]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
