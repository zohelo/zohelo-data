"""P4 PR 6 Dev trial (#3683, deliverable #3665): the readers against production, scratch only. Deleted before merge.

Reads production Gold read-only; writes only the object prefixes zz_dev_p6old/ and zz_dev_p6new/ (removed at the end,
also on failure). Every S3 write of the run goes through a guard that refuses any key outside those prefixes, and the
topics step (production keys only) is replaced by a no-op.

1. kpi.rows(): main's warehouse/kpi.py (dev/p6_old_kpi.py, the five frequency facts) against this branch's (the subject
   facts, curated: blocks) for every defined KPI: rows per KPI and row-level equality; read times.
2. Published files: gold.publish (v1 and v2) run twice into scratch prefixes, once with main's kpi.py and once with the
   branch's; every object compared old vs new (JSON without generated_at; parquet row level), then new vs the live
   production files 06_published/v1/ and v2/ (same rules; status.json and the v2 latest/briefs, which depend on the
   clock and the previous live copy, reported apart).
3. kpi_dimension and bridge_kpi_measure: the branch's compiled SQL run read-only against production, compared with
   gold.kpi_dimension (exact) and gold.bridge_kpi_measure (its columns); indicator_sk against gold.dim_indicator.
4. dbt build of the 48 subject-fact models (gold_external) and their tests against production with the catalogue
   attached READ_ONLY: result per node, time, snapshot ids before and after (unchanged).
5. warehouse/changed.py plan on production with the branch: the models it selects (full-rebuild estimate), the
   external models never selected.
6. semantic_manifest.json: MetricFlow SemanticManifestValidator.

python -m dev.p6_trial [--skip publish,dbt,...]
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
SCRATCH = ("zz_dev_p6old/", "zz_dev_p6new/")
VOLATILE = {"generated_at", "next_at", "checked_at", "next_run_at", "due_at", "age_hours"}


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


# ---- 1. kpi.rows old vs new ----


def table_rows(table: pa.Table) -> list[tuple]:
    cols = table.column_names
    return sorted(tuple(json.dumps(r[c], default=str) for c in cols) for r in table.to_pylist())


def kpi_compare(cat) -> dict:
    from dev import p6_old_kpi as old
    from warehouse import kpi as new

    concepts = new.defined()
    out = {"concepts": len(concepts)}
    t0 = time.time()
    r_old = old.read(cat, "gold", concepts, waits=(30, 60))
    out["old_read_s"] = round(time.time() - t0, 1)
    t0 = time.time()
    r_new = new.read(cat, "gold", concepts, waits=(30, 60))
    out["new_read_s"] = round(time.time() - t0, 1)
    out["old_meta"] = {k: v for k, v in r_old.items() if k not in ("inputs", "snapshots")}
    out["new_meta"] = {k: v for k, v in r_new.items() if k not in ("inputs", "snapshots")}
    if r_old["inputs"] is None or r_new["inputs"] is None:
        out["error"] = "inputs lost"
        return out
    out["new_inputs_rows"] = {k: v.num_rows for k, v in r_new["inputs"].items() if k.startswith("fact_")}
    out["old_inputs_rows"] = {k: v.num_rows for k, v in r_old["inputs"].items() if k.startswith("fact_")}
    a = old.rows(r_old["inputs"], concepts)
    b = new.rows(r_new["inputs"], concepts)
    differ, schema_differ, total = {}, [], [0, 0]
    for key in sorted(concepts):
        ta, tb = a[key], b[key]
        total[0] += ta.num_rows
        total[1] += tb.num_rows
        if ta.schema != tb.schema:
            schema_differ.append(key)
        if ta.num_rows != tb.num_rows or not ta.equals(tb):
            ra, rb = table_rows(ta), table_rows(tb)
            if ra != rb:
                sa, sb = set(ra), set(rb)
                differ[key] = {
                    "old": ta.num_rows,
                    "new": tb.num_rows,
                    "only_old": len(sa - sb),
                    "only_new": len(sb - sa),
                    "sample_old": sorted(sa - sb)[:2],
                    "sample_new": sorted(sb - sa)[:2],
                }
    out.update(
        {
            "rows_old": total[0],
            "rows_new": total[1],
            "kpis_identical": len(concepts) - len(differ),
            "kpis_differ": len(differ),
            "differ": dict(list(differ.items())[:15]),
            "schema_differ": schema_differ[:10],
            "column_order": list(next(iter(b.values())).column_names) if b else [],
        }
    )
    return out


# ---- 2. published files ----


def run_publish(label: str, use_old: bool) -> dict:
    from dev import p6_old_kpi
    import warehouse
    from warehouse import kpi as new_kpi
    from warehouse import publish, publish_v2

    prefix = f"zz_dev_p6{label}/"
    v1, v2 = prefix + "v1/", prefix + "v2/"
    module = p6_old_kpi if use_old else new_kpi
    sys.modules["warehouse.kpi"] = module
    warehouse.kpi = module
    publish.PREFIX = v1
    publish_v2.V2_PREFIX = v2
    original_write = getattr(publish_v2, "_p6_original_write", publish_v2.write)
    publish_v2._p6_original_write = original_write
    publish_v2.write = functools.partial(original_write, prefix=v2)
    publish.topics = lambda *a, **k: {"skipped": "trial"}
    t0 = time.time()
    try:
        result = publish.main(prefix=v1)
    finally:
        sys.modules["warehouse.kpi"] = new_kpi
        warehouse.kpi = new_kpi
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


def same(client, key_a: str, key_b: str) -> tuple[bool, str]:
    a, b = body(client, key_a), body(client, key_b)
    if a == b:
        return True, "bytes"
    if key_a.endswith(".parquet"):
        ta, tb = pq.read_table(io.BytesIO(a)), pq.read_table(io.BytesIO(b))
        if ta.schema != tb.schema:
            return False, f"schema {ta.schema.names} vs {tb.schema.names}"
        ra, rb = table_rows(ta), table_rows(tb)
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
        return False, f"{len(paths)} paths differ: {paths[:4]}"
    if key_a.endswith(".ics"):
        la = [x for x in a.decode().splitlines() if not x.startswith("DTSTAMP:")]
        lb = [x for x in b.decode().splitlines() if not x.startswith("DTSTAMP:")]
        if la == lb:
            return True, "ics without DTSTAMP"
        return False, f"ics lines differ: {sorted(set(la) ^ set(lb))[:4]}"
    return False, f"bytes {len(a)} vs {len(b)}"


def json_diff(a, b, path: str) -> list[str]:
    """The paths where two JSON documents differ, with both values (short)."""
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


def compare_prefixes(client, first: str, second: str, apart: tuple[str, ...]) -> dict:
    a, b = listing(client, first), listing(client, second)
    only_a, only_b = sorted(set(a) - set(b)), sorted(set(b) - set(a))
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
        "only_first": only_a[:20],
        "only_second": only_b[:20],
    }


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


# ---- 3. bridge and kpi_dimension ----


def dbt(args: list[str], profiles: str | None = None) -> tuple[int, str]:
    cmd = ["dbt", *args, "--profiles-dir", profiles or str(WH), "--target", "prod", "--no-partial-parse"]
    proc = subprocess.run(cmd, cwd=WH, capture_output=True, text=True, env={**os.environ, "DO_NOT_TRACK": "1"})
    out = proc.stdout + proc.stderr
    print(f"$ {' '.join(cmd)}\n{out[-5000:]}", flush=True)
    return proc.returncode, out


def bridge_check() -> dict:
    from ops import gold_keys

    code, _ = dbt(["compile", "--select", "bridge_kpi_measure", "kpi_dimension"], read_only_profiles())
    if code:
        return {"error": "dbt compile failed"}
    compiled = WH / "target" / "compiled" / "zohelo" / "models" / "gold"
    bridge_sql = (compiled / "bridge_kpi_measure.sql").read_text()
    dim_sql = (compiled / "kpi_dimension.sql").read_text()
    con = gold_keys.connect()
    con.execute(f"create temp table b as {bridge_sql}")
    prod_cols = [r[0] for r in con.execute("describe r2.gold.bridge_kpi_measure").fetchall()]
    new_cols = [r[0] for r in con.execute("describe b").fetchall()]
    shared = ", ".join(c for c in prod_cols if c in new_cols)
    bridge = con.execute(
        f"select (select count(*) from b), (select count(*) from r2.gold.bridge_kpi_measure), "
        f"(select count(*) from (select {shared} from b except all select {shared} from r2.gold.bridge_kpi_measure)), "
        f"(select count(*) from (select {shared} from r2.gold.bridge_kpi_measure except all select {shared} from b))"
    ).fetchone()
    sk = con.execute(
        "select count(*), count(i.measure_key), count(*) filter (where b.indicator_sk is null) "
        "from b left join r2.gold.dim_indicator as i "
        "on b.indicator_sk = i.indicator_sk and b.measure_key = i.measure_key"
    ).fetchone()
    # kpi_dimension over the branch's bridge
    dim_new = dim_sql.replace('"r2"."gold"."bridge_kpi_measure"', "b").replace("r2.gold.bridge_kpi_measure", "b")
    con.execute(f"create temp table d as {dim_new}")
    dim = con.execute(
        "select (select count(*) from d), (select count(*) from r2.gold.kpi_dimension), "
        "(select count(*) from (select * from d except all select * from r2.gold.kpi_dimension)), "
        "(select count(*) from (select * from r2.gold.kpi_dimension except all select * from d))"
    ).fetchone()
    con.close()
    return {
        "bridge_columns_new": new_cols,
        "bridge_rows_branch_prod_onlybranch_onlyprod": list(bridge),
        "indicator_sk_rows_matched_null": list(sk),
        "kpi_dimension_used_branch_bridge": dim_new != dim_sql,
        "kpi_dimension_rows_branch_prod_onlybranch_onlyprod": list(dim),
    }


# ---- 4. the external fact models ----


def read_only_profiles() -> str:
    import yaml

    spec = yaml.safe_load((WH / "profiles.yml").read_text())
    for attachment in spec["zohelo"]["outputs"]["prod"]["attach"]:
        attachment["read_only"] = True
    folder = Path("/tmp/p6_profiles")
    folder.mkdir(exist_ok=True)
    (folder / "profiles.yml").write_text(yaml.safe_dump(spec, sort_keys=False))
    return str(folder)


def fact_snapshots(cat, names: list[str]) -> dict[str, int | None]:
    out = {}
    for name in names:
        table = cat.load_table(("gold", name))
        out[name] = table.metadata.current_snapshot_id
    return out


NO_CREATE_SCHEMA = WH / "macros" / "zz_p6_trial_no_create_schema.sql"


def external_build(cat) -> dict:
    """dbt build of the fact models with the catalogue attached READ_ONLY. dbt runs CREATE SCHEMA IF NOT EXISTS for
    the schemas of the selected nodes, which a read-only attach refuses even for an existing namespace; a dev-only
    override of duckdb__create_schema (copied in for this build, removed after) makes it a no-op."""
    from warehouse import semantic

    names = semantic.facts()
    before = fact_snapshots(cat, names)
    NO_CREATE_SCHEMA.write_text(
        "{% macro duckdb__create_schema(relation) -%}{# p6 trial: read-only attach, no DDL #}{%- endmacro %}\n"
    )
    (WH / "target" / "run_results.json").unlink(missing_ok=True)
    t0 = time.time()
    try:
        code, _ = dbt(["build", "--select", "path:models/gold/facts"], read_only_profiles())
    finally:
        NO_CREATE_SCHEMA.unlink(missing_ok=True)
    seconds = round(time.time() - t0)
    after = fact_snapshots(cat, names)
    results = (
        json.loads((WH / "target" / "run_results.json").read_text())["results"]
        if (WH / "target" / "run_results.json").exists()
        else []
    )
    by_status: dict[str, int] = {}
    bad = []
    slow = []
    for r in results:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        if r["status"] not in ("success", "pass"):
            bad.append(
                {
                    "node": r["unique_id"].split(".", 2)[-1],
                    "status": r["status"],
                    "message": (r.get("message") or "")[:200],
                    "failures": r.get("failures"),
                }
            )
        slow.append((round(r.get("execution_time") or 0, 1), r["unique_id"].split(".", 2)[-1]))
    return {
        "exit_code": code,
        "seconds": seconds,
        "models": len(names),
        "by_status": by_status,
        "not_ok": bad[:15],
        "slowest": sorted(slow, reverse=True)[:8],
        "snapshots_unchanged": before == after,
        "changed_snapshots": {n: snapshot_note(cat, n, before[n]) for n in names if before[n] != after[n]},
    }


def snapshot_note(cat, name: str, before: int | None) -> dict:
    """Who wrote a fact during the build: the snapshots after ``before`` (a per-block writer's commit names its
    partitions; dbt, attached read-only, cannot commit)."""
    table = cat.load_table(("gold", name))
    newer = [s for s in table.metadata.snapshots if before is None or s.snapshot_id != before]
    newer = [
        s for s in newer if s.timestamp_ms >= (table.metadata.snapshot_by_id(before).timestamp_ms if before else 0)
    ]
    return {
        "snapshots_after": len(newer) - (1 if before else 0),
        "summaries": [
            {
                k: v
                for k, v in (s.summary.additional_properties if s.summary else {}).items()
                if k in ("added-data-files", "deleted-data-files", "changed-partition-count")
            }
            | {"operation": str(s.summary.operation) if s.summary else None}
            for s in newer
            if s.snapshot_id != before
        ][:3],
    }


# ---- 5. changed.py plan ----


def plan_check(cat) -> dict:
    from warehouse import changed

    meta = changed.manifest("prod")
    graph = changed.models(meta)
    externals = sorted(m["name"] for m in graph.values() if m["external"])
    t0 = time.time()
    plan = changed.plan(cat, meta)
    kinds: dict[str, int] = {}
    for reason in plan["reasons"].values():
        kinds[reason.split(":")[0]] = kinds.get(reason.split(":")[0], 0) + 1
    return {
        "plan_seconds": round(time.time() - t0),
        "models": len(graph),
        "externals": len(externals),
        "externals_selected": sorted(set(externals) & set(plan["select"])),
        "selected": len(plan["select"]),
        "why": kinds,
        "not_code_changed": {n: r for n, r in plan["reasons"].items() if not r.startswith("code changed")},
        "full_refresh": plan["full_refresh"],
        "waiting": plan["waiting"],
        "stalled": plan["stalled"],
    }


# ---- 6. MetricFlow ----


def metricflow() -> dict:
    from metricflow_semantic_interfaces.implementations.semantic_manifest import PydanticSemanticManifest
    from metricflow_semantic_interfaces.validations.semantic_manifest_validator import SemanticManifestValidator

    code, _ = dbt(["parse"])
    semantic = json.loads((WH / "target" / "semantic_manifest.json").read_text())
    result = SemanticManifestValidator().validate_semantic_manifest(PydanticSemanticManifest.parse_obj(semantic))
    facts = [m["name"] for m in semantic["semantic_models"] if m["name"].startswith("fact_")]
    return {
        "parse_exit": code,
        "semantic_models": len(semantic["semantic_models"]),
        "fact_semantic_models": len(facts),
        "metrics": len(semantic["metrics"]),
        "errors_warnings_future": [len(result.errors), len(result.warnings), len(result.future_errors)],
        "errors": [str(e)[:300] for e in result.errors[:5]],
    }


def main(argv: list[str]) -> int:
    skip = set(argv[argv.index("--skip") + 1].split(",")) if "--skip" in argv else set()
    tmp = "/mnt/duckdb_tmp"
    subprocess.run(["sudo", "mkdir", "-p", tmp], check=False)
    subprocess.run(["sudo", "chown", str(os.getuid()), tmp], check=False)
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp if Path(tmp).is_dir() and os.access(tmp, os.W_OK) else "/tmp/duckdb_tmp"
    install_guard()
    from ingestion.common.r2 import catalog

    cat = catalog()
    status = 0
    steps = [
        ("p6 metricflow", "metricflow", metricflow),
        ("p6 kpi rows old vs new", "kpi", lambda: kpi_compare(cat)),
        ("p6 bridge and kpi_dimension", "bridge", bridge_check),
        ("p6 external fact models (dbt build, read-only)", "dbt", lambda: external_build(cat)),
        ("p6 changed plan", "plan", lambda: plan_check(cat)),
    ]
    try:
        note("p6 leftover scratch", drop_scratch(raw_client()))
        for title, key, step in steps:
            if key in skip:
                continue
            try:
                note(title, step())
            except Exception as exc:
                import traceback

                status = 1
                note(
                    title + " crashed",
                    {"error": f"{type(exc).__name__}: {exc}"[:1500], "tb": traceback.format_exc()[-2500:]},
                    "error",
                )
        if "publish" not in skip:
            try:
                old = run_publish("old", use_old=True)
                note("p6 publish old (main's kpi.py)", old)
                new = run_publish("new", use_old=False)
                note("p6 publish new (branch kpi.py)", new)
                client = raw_client()
                apart = ("status.json", "latest.json", "briefs.json")
                note(
                    "p6 published v1 old vs new",
                    compare_prefixes(client, "zz_dev_p6old/v1/", "zz_dev_p6new/v1/", ("status.json",)),
                )
                note(
                    "p6 published v2 old vs new",
                    compare_prefixes(client, "zz_dev_p6old/v2/", "zz_dev_p6new/v2/", ("status.json",)),
                )
                note(
                    "p6 published v1 production vs new",
                    compare_prefixes(client, "06_published/v1/", "zz_dev_p6new/v1/", ("status.json",)),
                )
                note(
                    "p6 published v2 production vs new",
                    compare_prefixes(client, "06_published/v2/", "zz_dev_p6new/v2/", apart),
                )
                live = json.loads(body(client, "06_published/v1/catalog/catalog.json")).get("generated_at")
                note("p6 production v1 generated_at", {"generated_at": live})
            except Exception as exc:
                import traceback

                status = 1
                note(
                    "p6 publish crashed",
                    {"error": f"{type(exc).__name__}: {exc}"[:1500], "tb": traceback.format_exc()[-2500:]},
                    "error",
                )
    finally:
        note("p6 scratch dropped", drop_scratch(raw_client()))
        shutil.rmtree("/tmp/p6_profiles", ignore_errors=True)
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
