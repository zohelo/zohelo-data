"""Dev trial of #3687 (Gold P4 #3665): the per-block writer's commit phases.

1. Read-only: the production Gold tables a Eurostat run commits to (gold.eurostat_* and gold.fact_*): seconds to load
   each table and read its file list (the `load` and `state` phases at production size), its manifests and data files.
2. Scratch: a Eurostat run of this branch's writer into zz_dev_p4c (namespace and prefix), on the smallest Silver
   blocks, with COMMIT_EVERY lowered so each table gets several commits; its notices show commit_phases.
3. Optional second pass (rebuild_every): the same blocks rebuilt (a changed model digest), COMMIT_EVERY=rebuild_every,
   so every commit also deletes the blocks' earlier files from tables that hold a manifest per earlier commit.
4. The scratch namespace and its objects are removed at the start and at the end.

Deleted before merge. python -m dev.p4c_trial [blocks] [commit_every] [minutes] [rebuild_every]
"""

from __future__ import annotations

import json
import sys
import time

from ingestion.common import bronze_files as bf
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from warehouse import observations as obs

NS = "zz_dev_p4c"


def note(title: str, data, level: str = "notice") -> None:
    text = json.dumps(data, default=str, separators=(",", ":"))
    print(f"=== {title}: {text}", flush=True)
    text = text[:3880].replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{level} title={title}::{text}", flush=True)


def drop(cat, client, ns: str) -> dict:
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    out = {"tables": 0, "errors": {}, "objects": 0}
    for attempt in range(8):
        listed = list(cat.list_tables(ns)) if (ns,) in cat.list_namespaces() else []
        if not listed:
            break
        for t in listed:
            try:
                cat.drop_table(t)
                out["tables"] += 1
            except Exception as exc:
                key = f"{type(exc).__name__}: {str(exc)[:160]}"
                out["errors"][key] = out["errors"].get(key, 0) + 1
            time.sleep(0.5)
        time.sleep(5 * (attempt + 1))
    for _ in range(6):
        try:
            if (ns,) in cat.list_namespaces():
                cat.drop_namespace(ns)
        except Exception as exc:
            print(json.dumps({"drop_namespace": ns, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}), flush=True)
        if (ns,) not in cat.list_namespaces():
            break
        time.sleep(10)
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=ns + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            out["objects"] += len(keys)
    out["namespace_left"] = (ns,) in cat.list_namespaces()
    return out


def production_probe(cat) -> dict:
    """Read-only: load and file-list seconds, manifests and data files of the tables a Eurostat run commits to."""
    names = [f"eurostat_{t}" for t in obs.TABLES] + sorted(obs.fact_tables(cat, "gold"))
    out = {}
    for name in names:
        started = time.monotonic()
        table = bf.retry(lambda n=name: cat.load_table(("gold", n)), "load_table")
        loaded = time.monotonic()
        column = table.spec().fields[0].name
        held = et.state(table, column)
        listed = time.monotonic()
        snapshot = table.current_snapshot()
        manifests = len(snapshot.manifests(table.io)) if snapshot else 0
        out[name] = {
            "load": round(loaded - started, 1),
            "state": round(listed - loaded, 1),
            "manifests": manifests,
            "data_files": sum(len(v["paths"]) for v in held.values()),
            "partitions": len(held),
            "snapshots": len(table.metadata.snapshots),
        }
        print(json.dumps({"probe": name, **out[name]}), flush=True)
    return out


def main(argv: list[str]) -> int:
    blocks = int(argv[0]) if argv else 60
    obs.COMMIT_EVERY = int(argv[1]) if len(argv) > 1 else 10
    minutes = float(argv[2]) if len(argv) > 2 else 30
    cat, client = catalog(), s3()
    note("p4c cleanup before", drop(cat, client, NS))
    probe = production_probe(cat)
    compact = {
        k.removeprefix("eurostat_").removeprefix("fact_"): [v["load"], v["state"], v["manifests"], v["data_files"]]
        for k, v in probe.items()
    }
    note("p4c production tables (load s, state s, manifests, data files)", compact)
    silver = obs.silver_blocks(cat, "eurostat")
    chosen = sorted((b for b, v in silver.items() if v["rows"] >= 1000), key=lambda b: (silver[b]["bytes"], b))[:blocks]
    print(json.dumps({"chosen": chosen, "rows": sum(silver[b]["rows"] for b in chosen)}), flush=True)
    rebuild_every = int(argv[3]) if len(argv) > 3 else 0
    keys = ("result", "built", "rows", "commit_seconds", "commit_wall", "commit_phase_seconds", "minutes")
    code = 1
    try:
        argv_run = ["--source", "eurostat", "--trial", NS, "--minutes", str(minutes), "--only", *chosen]
        summary = obs.run(argv_run)
        note("p4c trial result", {k: summary.get(k) for k in keys} | {"commit_every": obs.COMMIT_EVERY})
        code = 0 if summary.get("built") else 1
        if rebuild_every and code == 0:
            digest = obs.model_digest
            obs.model_digest = lambda source: digest(source) + "-p4c-rebuild"  # every block's recipe changes
            obs.COMMIT_EVERY = rebuild_every
            again = obs.run(argv_run)
            note("p4c trial rebuild result", {k: again.get(k) for k in keys} | {"commit_every": obs.COMMIT_EVERY})
            code = 0 if again.get("built") == summary.get("built") else 1
    finally:
        note("p4c cleanup after", drop(cat, client, NS))
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
