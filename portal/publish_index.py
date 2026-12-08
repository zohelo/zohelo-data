#!/usr/bin/env python3
"""Publish the portal file index directly from the live Cloudflare R2 buckets.

The portal is internal and reflects live R2 state. No Google Drive inventory,
release pointer, or publication manifest is consulted.

Tables the R2 Data Catalog places in its default location (``__r2_data_catalog/<uuid>/...``,
every dbt-built Silver and Gold table) are shown under their layer folder by table name
(``04_gold/<table>/...``); downloads still use the real key (#2179). The catalog's own
folder is otherwise not listed.

A concurrent ``silver_gold.build`` swaps tables while this job runs (dbt creates
``<table>__dbt_tmp``, renames the old table to ``__dbt_backup``, renames, drops), so a listed table
can be gone by the time it is loaded. dbt's temporary and backup tables are never shown; the listed
tables not found are re-checked together after one short wait, and those still missing are skipped
with a warning annotation and picked up by the next refresh (#2825). More than 3 skipped tables, or
more than 10% of those listed, fail the job: R2 answers the same 404 for a bad credential. Any other
error fails the job.

Both buckets are listed page by page. R2 answers ``ServiceUnavailable`` or ``SlowDown`` ("Reduce your
concurrent request rate for the same object") when several clients list a bucket at once, and botocore's own
8 attempts end after about 100 s. A throttled page is read again after a growing wait, at most 10 minutes of
waiting per run; the pages already read are kept. Past that the job fails and nothing is written (#2947).
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import hashlib
import json
import mimetypes
import os
from pathlib import PurePosixPath
import time

from botocore.exceptions import ClientError

INDEX_ROOT = "_portal_index/v1/"
CURRENT_KEY = INDEX_ROOT + "current.json"
FOLDER = "application/vnd.google-apps.folder"
ROOT_ID = "r2-root-zohelo-data"
CATALOG_PREFIX = "__r2_data_catalog/"
EXCLUDED_LAKEHOUSE_PREFIXES = (
    CATALOG_PREFIX,
    "_portal_index/",
    "_portal_catalog/",
)
# Catalog namespaces shown in the portal and the layer folder their tables appear in. dbt writes every table to the
# catalog's default location (__r2_data_catalog/<uuid>/), so the folder is only where the index shows it: gold_stage
# (the Gold layer's staging, Gold redesign P2) under the Gold folder, in its own subfolder, so a staging table and a
# gold table of the same name (both exist until the old gold copies are retired) never share a folder.
NAMESPACE_LAYERS = {"bronze": "02_bronze", "silver": "03_silver", "gold": "04_gold", "gold_stage": "04_gold/gold_stage"}
# Intermediate tables dbt creates and drops while it swaps a table in (silver_gold.build).
DBT_SWAP_SUFFIXES = ("__dbt_tmp", "__dbt_backup")
# Wait before re-checking the listed tables that were not found (a swap takes a few seconds).
SWAP_RECHECK_SECONDS = 15
# R2 answers 404 both for a missing table and for a missing or expired credential, so more skips
# than a concurrent build can explain fail the job instead of publishing a degraded index.
MAX_SKIPPED_TABLES = 3
MAX_SKIPPED_SHARE = 0.10
# R2's answers to too many concurrent requests on one bucket; any other error fails at once.
THROTTLED_CODES = ("ServiceUnavailable", "SlowDown")
# Waits before a throttled list page is read again (after botocore's own attempts), and their sum per run.
THROTTLE_WAITS_SECONDS = (15, 30, 60, 120, 240)
THROTTLE_BUDGET_SECONDS = 600


def load_or_none(cat, identifier, retry):
    """Load a listed table; None when the catalog does not find it (dropped or mid-swap)."""
    from pyiceberg.exceptions import NoSuchTableError

    try:
        return retry(lambda: cat.load_table(identifier), f"load {'.'.join(identifier)}")
    except NoSuchTableError:
        return None


def catalog_folders(cat=None, recheck_seconds=SWAP_RECHECK_SECONDS):
    """Bucket key prefix of every catalog-located table in a shown namespace → its display folder."""
    from urllib.parse import urlsplit

    from pyiceberg.exceptions import NoSuchNamespaceError

    from ingestion.common.bronze_files import retry
    from ingestion.common.report import annotate

    if cat is None:
        from ingestion.common.r2 import catalog

        cat = catalog()
    listed = []
    for namespace, layer in NAMESPACE_LAYERS.items():
        try:
            identifiers = retry(lambda namespace=namespace: cat.list_tables(namespace), f"list {namespace}")
        except NoSuchNamespaceError:  # gold_stage exists once its first table is built
            continue
        listed += [(layer, i) for i in identifiers if not i[-1].endswith(DBT_SWAP_SUFFIXES)]
    tables = {}
    missing = []
    for layer, identifier in listed:
        table = load_or_none(cat, identifier, retry)
        if table is None:
            missing.append((layer, identifier))
        else:
            tables[identifier] = (layer, table)
    skipped = []
    if missing:
        time.sleep(recheck_seconds)  # one wait for all first-pass misses
        for layer, identifier in missing:
            table = load_or_none(cat, identifier, retry)
            if table is None:
                skipped.append(".".join(identifier))
            else:
                tables[identifier] = (layer, table)
    if skipped:
        data = {"listed": len(listed), "tables": skipped}
        if len(skipped) > MAX_SKIPPED_TABLES or len(skipped) > MAX_SKIPPED_SHARE * len(listed):
            annotate("error", "serving.refresh_index: too many tables not found", data)
            raise RuntimeError(
                f"{len(skipped)} of {len(listed)} listed tables not found after a re-check "
                "(more than a concurrent build explains; check the catalog credential)"
            )
        annotate("warning", "serving.refresh_index: tables skipped", {"reason": "concurrent build", **data})
    folders = {}
    for identifier, (layer, table) in tables.items():
        location = urlsplit(table.location()).path.strip("/") + "/"
        if location.startswith(CATALOG_PREFIX):
            folders[location] = f"{layer}/{identifier[-1]}/"
    return folders


def list_pages(s3, bucket, prefix="", waited=None, sleep=time.sleep):
    """Pages of ListObjectsV2 for a bucket. A throttled page is read again after a wait, keeping the pages
    already read; ``waited`` ({"seconds", "retries"}) is the run's shared count, bounded by
    THROTTLE_BUDGET_SECONDS."""
    waited = {"seconds": 0, "retries": 0} if waited is None else waited
    request = {"Bucket": bucket}
    if prefix:
        request["Prefix"] = prefix
    while True:
        attempt = 0
        while True:
            try:
                page = s3.list_objects_v2(**request)
                break
            except ClientError as exc:
                code = str(exc.response.get("Error", {}).get("Code", ""))
                wait = THROTTLE_WAITS_SECONDS[attempt] if attempt < len(THROTTLE_WAITS_SECONDS) else None
                if code not in THROTTLED_CODES or wait is None or waited["seconds"] + wait > THROTTLE_BUDGET_SECONDS:
                    raise
                note = {"status": "throttled", "bucket": bucket, "code": code, "wait_seconds": wait}
                print(json.dumps(note), flush=True)
                sleep(wait)
                waited["seconds"] += wait
                waited["retries"] += 1
                attempt += 1
        yield page
        if not page.get("IsTruncated"):
            return
        request["ContinuationToken"] = page["NextContinuationToken"]


def display_key(bucket, lakehouse, key, folders):
    """The path an object is shown at, or None when it is not shown."""
    if bucket != lakehouse:
        return key
    if key.startswith(CATALOG_PREFIX):
        for location, folder in folders.items():
            if key.startswith(location):
                return folder + key[len(location) :]
        return None
    if any(key.startswith(p) for p in EXCLUDED_LAKEHOUSE_PREFIXES):
        return None
    return key


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing {name}")
    return value


def shard(value):
    return hashlib.sha256(value.encode()).hexdigest()[:2]


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def folder_id(path):
    return "r2f-" + hashlib.sha256(("folder:" + path).encode()).hexdigest()[:32]


def object_id(bucket, key):
    return "r2o-" + hashlib.sha256((bucket + "\n" + key).encode()).hexdigest()[:40]


def iso(value):
    if value is None:
        return None
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def mime_for(key):
    guessed, _ = mimetypes.guess_type(key)
    if guessed:
        return guessed
    suffix = PurePosixPath(key).suffix.lower()
    return {
        ".parquet": "application/vnd.apache.parquet",
        ".jsonl": "application/x-ndjson",
        ".ndjson": "application/x-ndjson",
        ".gz": "application/gzip",
        ".bin": "application/octet-stream",
    }.get(suffix, "application/octet-stream")


def parent_path(path):
    parent = str(PurePosixPath(path).parent)
    return "" if parent == "." else parent


def add_record(ids, parents, identity, meta, extra=None):
    record = {"meta": meta}
    if extra:
        record.update(extra)
    ids[shard(identity)][identity] = record
    for parent in meta.get("parents", []):
        parents[shard(parent)].setdefault(parent, []).append(meta)


def main():
    lakehouse = required("STORAGE_LAKEHOUSE_BUCKET_NAME")
    landing = required("STORAGE_LANDING_BUCKET_NAME")
    from ingestion.common.r2 import storage_client

    s3 = storage_client()  # the shared client: every throttled request waits and is sent again (#2985)

    table_folders = catalog_folders()
    waited = {"seconds": 0, "retries": 0}
    live = []
    folders = set()
    digest = hashlib.sha256()
    source_files = 0
    source_bytes = 0

    for bucket in (landing, lakehouse):
        for page in list_pages(s3, bucket, waited=waited):
            for item in page.get("Contents", []):
                key = str(item["Key"])
                shown = display_key(bucket, lakehouse, key, table_folders)
                if shown is None:
                    continue
                if key.endswith("/") and int(item.get("Size", 0)) == 0:
                    parts = [p for p in shown.strip("/").split("/") if p]
                    for i in range(1, len(parts) + 1):
                        folders.add("/".join(parts[:i]))
                    continue
                parts = [p for p in shown.split("/") if p]
                if not parts:
                    continue
                for i in range(1, len(parts)):
                    folders.add("/".join(parts[:i]))
                size = int(item.get("Size", 0))
                modified = iso(item.get("LastModified"))
                etag = str(item.get("ETag", "")).strip('"')
                live.append((bucket, key, shown, size, modified, etag))
                source_files += 1
                source_bytes += size
                digest.update(f"{bucket}\0{key}\0{shown}\0{size}\0{modified}\0{etag}\n".encode())

    if waited["retries"]:
        from ingestion.common.report import annotate

        data = {"reason": "R2 concurrent requests", **waited}
        annotate("warning", "serving.refresh_index: bucket listing throttled", data)

    source_inventory_sha256 = digest.hexdigest()
    source_run = source_inventory_sha256[:24]
    prefix = f"{INDEX_ROOT}{source_run}"

    try:
        current = json.loads(s3.get_object(Bucket=lakehouse, Key=CURRENT_KEY)["Body"].read())
        if (
            current.get("format_version") == 1
            and current.get("source_inventory_sha256") == source_inventory_sha256
            and current.get("index_mode") == "live-r2"
        ):
            print(json.dumps({"status": "current", "source_run": source_run, "source_files": source_files}))
            return 0
    except s3.exceptions.NoSuchKey:
        pass  # first publication: no current index yet
    except json.JSONDecodeError as exc:
        print(json.dumps({"status": "warning", "current_index": "unreadable", "error": str(exc)[:200]}), flush=True)

    ids = {f"{i:02x}": {} for i in range(256)}
    parents = {f"{i:02x}": {} for i in range(256)}

    root_meta = {
        "id": ROOT_ID,
        "name": "zohelo-data",
        "mimeType": FOLDER,
        "parents": ["root"],
        "trashed": False,
        "capabilities": {"canDownload": False},
    }
    add_record(ids, parents, ROOT_ID, root_meta)

    for path in sorted(folders, key=lambda p: (p.count("/"), p)):
        identity = folder_id(path)
        parent = parent_path(path)
        meta = {
            "id": identity,
            "name": PurePosixPath(path).name,
            "mimeType": FOLDER,
            "parents": [folder_id(parent) if parent else ROOT_ID],
            "trashed": False,
            "capabilities": {"canDownload": False},
        }
        add_record(ids, parents, identity, meta)

    for bucket, key, shown, size, modified, etag in live:
        path = shown.strip("/")
        parent = parent_path(path)
        identity = object_id(bucket, key)
        meta = {
            "id": identity,
            "name": PurePosixPath(key).name,
            "mimeType": mime_for(key),
            "size": str(size),
            "modifiedTime": modified,
            "version": etag or None,
            "parents": [folder_id(parent) if parent else ROOT_ID],
            "trashed": False,
            "capabilities": {"canDownload": True},
        }
        meta = {k: v for k, v in meta.items() if v is not None}
        add_record(ids, parents, identity, meta, {"r2": {"bucket": bucket, "key": key}})

    for table in parents.values():
        for rows in table.values():
            rows.sort(key=lambda x: (x.get("mimeType") != FOLDER, str(x.get("name", "")).lower(), str(x.get("id", ""))))

    uploads = []
    for part, value in ids.items():
        uploads.append((f"{prefix}/ids/{part}.json", compact(value)))
    for part, value in parents.items():
        uploads.append((f"{prefix}/parents/{part}.json", compact(value)))

    def put(item):
        key, body = item
        s3.put_object(
            Bucket=lakehouse,
            Key=key,
            Body=body,
            ContentType="application/json",
            CacheControl="private, max-age=31536000, immutable",
        )

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(put, uploads))

    pointer = {
        "format_version": 1,
        "index_mode": "live-r2",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "source_run": source_run,
        "source_inventory_sha256": source_inventory_sha256,
        "source_root_id": ROOT_ID,
        "source_files": source_files,
        "source_bytes": source_bytes,
        "index_prefix": prefix,
        "id_shards": 256,
        "parent_shards": 256,
        "excluded_prefixes": list(EXCLUDED_LAKEHOUSE_PREFIXES),
    }
    s3.put_object(
        Bucket=lakehouse,
        Key=CURRENT_KEY,
        Body=compact(pointer),
        ContentType="application/json",
        CacheControl="no-store",
    )
    pruned = prune_previous(s3, lakehouse, prefix + "/", waited)
    print(json.dumps({"status": "published", "pruned_previous_objects": pruned, **pointer}, sort_keys=True))
    return 0


def prune_previous(s3, bucket, keep_prefix, waited=None):
    """Delete earlier index versions; only the current pointer and its index are kept."""
    stale = []
    for page in list_pages(s3, bucket, INDEX_ROOT, waited):
        for item in page.get("Contents", []):
            if item["Key"] != CURRENT_KEY and not item["Key"].startswith(keep_prefix):
                stale.append({"Key": item["Key"]})
    for start in range(0, len(stale), 1000):
        s3.delete_objects(Bucket=bucket, Delete={"Objects": stale[start : start + 1000], "Quiet": True})
    return len(stale)


if __name__ == "__main__":
    raise SystemExit(main())
