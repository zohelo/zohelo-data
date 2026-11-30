"""Dev trial of #3169 on the branch's code (latest.remove dropping 0-row files).

1. Scratch: namespace zz_dev_3169, one table partitioned by entity like a bulk_bronze table; files A (0 rows, as an empty
   Landing list loads; superseded), B (2 rows, entity e1; superseded), C (0 rows; latest, must stay), D (1 row, e2).
   Runs latest.remove for A and B and checks the file list and rows; runs drop_files again (idempotent). Everything written is removed at the end (finally).
2. Production, read-only: bronze.nfz_contracts_agreements, the superseded hashes prune() reports without apply, their
   files' record counts and partition values, and what remove() would drop. Nothing is written there. Never merged.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

import pyarrow as pa
import pyarrow.parquet as pq

from ingestion.common import bronze_files as bf
from ingestion.common import latest
from ingestion.common.r2 import catalog, landing_objects, req, s3
from ingestion.common.report import annotate

SCRATCH = "zz_dev_3169"
TABLE = (SCRATCH, "prune_empty")
COLUMNS = [("entity", "VARCHAR"), ("raw_sha256", "VARCHAR"), ("value_text", "VARCHAR")]
A, B, C, D = ("a" * 64, "b" * 64, "c" * 64, "d" * 64)


def note(title, data):
    text = json.dumps(data, default=str)
    print(f"### {title}: {text}", flush=True)
    annotate("notice", title, json.loads(text) if len(text) <= 3900 else {"truncated": text[:3800]})


def state(cat):
    table = cat.load_table(TABLE)
    files = table.inspect.data_files()
    listing = sorted(
        (p.rsplit("/", 1)[-1][:6], int(n), (part or {}).get("entity"))
        for p, n, part in zip(
            files.column("file_path").to_pylist(),
            files.column("record_count").to_pylist(),
            files.column("partition").to_pylist(),
            strict=True,
        )
    )
    rows = table.scan().to_arrow().num_rows
    return {"files": listing, "rows": rows, "loaded_hashes": sorted(h[:6] for h in bf.loaded_hashes(table))}


def load(cat, client, lake, table_id, data) -> None:
    """One commit (one manifest) with these files: hash -> (entity, rows)."""
    schema = pa.schema([(n, pa.string()) for n, _ in COLUMNS])
    uris = []
    with tempfile.TemporaryDirectory() as tmp:
        for digest, (entity, count) in data.items():
            table = pa.table(
                {"entity": [entity] * count, "raw_sha256": [digest] * count, "value_text": ["1"] * count},
                schema=schema,
            )
            path = Path(tmp) / f"{digest}.parquet"
            pq.write_table(table, path, compression="zstd")
            uris.append(bf.upload(client, lake, f"{SCRATCH}/{table_id[1]}/{entity}/{digest}.parquet", path, digest))
    bf.commit(cat, table_id, uris, ["entity", "raw_sha256"], "zz-dev-3169")


def scratch2(cat, client, lake) -> None:
    """C in its own manifest: the branch's remove(A, B) keeps it. Second table: main's scoped delete of B alone with
    C in the same manifest drops C (PyIceberg's strict metrics evaluator: a 0-row file 'matches' any filter)."""
    global TABLE
    first = TABLE
    TABLE = (SCRATCH, "own_manifest")
    bf.ensure_table(cat, TABLE, COLUMNS, "entity")
    load(cat, client, lake, TABLE, {A: ("e1", 0), B: ("e1", 2), D: ("e2", 1)})
    load(cat, client, lake, TABLE, {C: ("e3", 0)})
    removed = latest.remove(cat, TABLE, cat.load_table(TABLE), [A, B])
    note("3169 trial 5 C in its own manifest, after remove(A, B)", {"removed": removed, **state(cat)})
    TABLE = (SCRATCH, "main_scoped_delete")
    bf.ensure_table(cat, TABLE, COLUMNS, "entity")
    load(cat, client, lake, TABLE, {B: ("e1", 2), C: ("e3", 0), D: ("e2", 1)})
    from pyiceberg.expressions import And, EqualTo, In

    cat.load_table(TABLE).delete(And(EqualTo("entity", "e1"), In("raw_sha256", [B])))
    note("3169 trial 6 one manifest, main's scoped delete of B only", state(cat))
    TABLE = first


def scratch(cat, client, lake) -> None:
    bf.ensure_table(cat, TABLE, COLUMNS, "entity")
    schema = bf.arrow_schema(COLUMNS) if hasattr(bf, "arrow_schema") else None
    schema = schema or pa.schema([(n, pa.string()) for n, _ in COLUMNS])
    data = {
        A: ("e1", 0),
        B: ("e1", 2),
        C: ("e3", 0),
        D: ("e2", 1),
    }
    uris = []
    with tempfile.TemporaryDirectory() as tmp:
        for digest, (entity, count) in data.items():
            table = pa.table(
                {"entity": [entity] * count, "raw_sha256": [digest] * count, "value_text": ["1"] * count},
                schema=schema,
            )
            path = Path(tmp) / f"{digest}.parquet"
            pq.write_table(table, path, compression="zstd")
            uris.append(bf.upload(client, lake, f"{SCRATCH}/bronze/{entity}/{digest}.parquet", path, digest))
    bf.commit(cat, TABLE, uris, ["entity", "raw_sha256"], "zz-dev-3169")
    note("3169 trial 1 loaded", state(cat))
    groups = latest.partition_groups(cat.load_table(TABLE), [A, B])
    note("3169 trial 2 partition groups of A, B (main skips a group without values)", [[g[0], [h[:6] for h in g[1]]] for g in groups])
    removed = latest.remove(cat, TABLE, cat.load_table(TABLE), [A, B])
    note("3169 trial 3 one manifest, after latest.remove(A, B)", {"removed": removed, **state(cat)})
    latest.drop_files(cat, TABLE, {f"s3://{lake}/{SCRATCH}/bronze/e1/{A}.parquet"})
    note("3169 trial 4 drop_files again (no-op)", state(cat))


def production(cat) -> None:
    source = "nfz_contracts"
    meta = landing_objects(s3(), req("STORAGE_LANDING_BUCKET_NAME"), source)
    known = {d for d, item in meta.items() if item.get("snapshot_paths")}
    keep = latest.keep_digests(meta)
    for table_id in bf.SOURCE_TABLES[source][0]:
        table = cat.load_table(table_id)
        held = bf.loaded_hashes(table)
        old = sorted((held & known) - keep)
        files = table.inspect.data_files()
        detail = [
            (p.rsplit("/", 1)[-1][:8], int(n), (part or {}).get("entity"))
            for p, n, part in zip(
                files.column("file_path").to_pylist(),
                files.column("record_count").to_pylist(),
                files.column("partition").to_pylist(),
                strict=True,
            )
            if p.rsplit("/", 1)[-1].split(".", 1)[0] in set(old)
        ]
        empty = latest.empty_files(table, old)
        note(
            f"3169 prod {'.'.join(table_id)}",
            {
                "files": len(held),
                "superseded": [h[:8] for h in old],
                "their_files": detail,
                "would_drop_empty": sorted(h[:8] for h in empty),
                "also_rows": sorted(h[:8] for h in latest.nonempty_hashes(table, set(empty))),
                "entities_of_superseded": sorted(
                    {p["entity"] for h in old for p in meta[h].get("snapshot_paths", [])}
                ),
            },
        )


def main(argv) -> int:
    cat, client, lake = catalog(), s3(), req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    try:
        scratch(cat, client, lake)
        scratch2(cat, client, lake)
        production(cat)
    finally:
        removed = 0
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=lake, Prefix=f"{SCRATCH}/"):
            for obj in page.get("Contents", []):
                client.delete_object(Bucket=lake, Key=obj["Key"])
                removed += 1
        dropped = []
        try:
            for ident in cat.list_tables(SCRATCH):
                cat.drop_table(ident)
                dropped.append(ident[-1])
            cat.drop_namespace(SCRATCH)
        except Exception as exc:  # noqa: BLE001
            print("drop failed", exc)
        note("3169 trial cleanup", {"objects_removed": removed, "tables_dropped": dropped})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
