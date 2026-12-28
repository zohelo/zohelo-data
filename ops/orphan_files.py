#!/usr/bin/env python3
"""Find (and with --delete remove) table data files no Iceberg snapshot references.

R2 Data Catalog maintenance expires snapshots but never removes orphan files: files
left by failed commits, by tables that were dropped or replaced, or by earlier loaders.
Everything under the layer folders (02_bronze/, 03_silver/, 04_gold/) and the catalog's
own default table location (__r2_data_catalog/, where dbt-built tables live) of the
lakehouse bucket is scanned, including folders no table points to any more. A file counts as
referenced when ANY snapshot of ANY table in ANY namespace references it (zero-copy
tables share files). Only Parquet files older than --min-age-hours are candidates (an
in-flight load may not have committed yet). Without --delete nothing is written. With --delete, the files are
removed only with --approve CODE, the code the report prints for exactly this list (ops/cost/approval.py).
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import time
import traceback
from typing import Any
from urllib.parse import urlsplit

from ingestion.common.bronze_files import retry
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from ops.cost.approval import gate
from ops.stored_copy import open_copies

LAYERS = ("02_bronze/", "03_silver/", "04_gold/", "__r2_data_catalog/")


MIN_DELETE_AGE_HOURS = 24
MAX_ORPHAN_SHARE = 0.5  # refuse --delete when orphans exceed this share of a prefix's bytes
TABLE_ATTEMPTS = 4  # reads of one table while it is being written (table_files)
RECHECK_SECONDS = 30  # before the tables the catalogue called missing are checked again
SKIP_CAP = 3  # tables or namespaces outside scratch that may go missing during one scan


def namespaces(cat, parent: tuple = ()) -> list[tuple]:
    """Every namespace, nested ones included."""
    found = []
    listed = retry(lambda: cat.list_namespaces(parent) if parent else cat.list_namespaces(), "list namespaces")
    for ns in listed:
        found += [ns, *namespaces(cat, ns)]
    return found


def table_files(cat, identifier) -> tuple[str, set[str]] | None:
    """A table's folder and the object keys of every data file any of its snapshots references; None when the
    catalogue answers that the table does not exist (an answer R2 also gives for a missing or expired credential,
    portal/publish_index.py, so referenced_files checks every such table again before anything is deleted). A table
    being written while it is read (a commit or a snapshot expiry removes a manifest between the load and the read)
    is loaded and read again; one that still cannot be read stops the run."""
    from pyiceberg.exceptions import NoSuchNamespaceError, NoSuchTableError

    for attempt in range(TABLE_ATTEMPTS):
        try:
            table = retry(lambda: cat.load_table(identifier), f"load {identifier}")
        except (NoSuchTableError, NoSuchNamespaceError):
            return None
        try:
            keys: set[str] = set()
            # Manifests read directly: table.inspect.all_files() decodes column bounds and
            # fails on bounds truncated inside a UTF-8 character (Polish names, pyiceberg 0.12).
            seen: set[str] = set()
            for snapshot in table.snapshots():
                for manifest in snapshot.manifests(table.io):
                    if manifest.manifest_path in seen:
                        continue
                    seen.add(manifest.manifest_path)
                    for entry in manifest.fetch_manifest_entry(table.io, discard_deleted=False):
                        keys.add(urlsplit(entry.data_file.file_path).path.lstrip("/"))
            return urlsplit(table.location()).path.strip("/"), keys
        except OSError:
            if attempt == TABLE_ATTEMPTS - 1:
                raise
            print(json.dumps({"status": "table_reread", "table": ".".join(identifier), "attempt": attempt + 1}))
            time.sleep(30 * (attempt + 1))
    raise RuntimeError(f"{identifier}: not read")  # not reached: the last attempt returns or raises


def listed_tables(cat) -> tuple[set[tuple], set[tuple]]:
    """Every table of every namespace, and the namespaces the catalogue answered do not exist."""
    from pyiceberg.exceptions import NoSuchNamespaceError

    tables: set[tuple] = set()
    missing: set[tuple] = set()
    for namespace in namespaces(cat):
        # Catalog reads are retried: the scan takes ~45 min and the catalog closes idle
        # connections, which once failed the approved --delete run before it deleted (#865).
        try:
            tables |= {tuple(i) for i in retry(lambda n=namespace: cat.list_tables(n), f"list {namespace}")}
        except NoSuchNamespaceError:
            missing.add(tuple(namespace))
    return tables, missing


def scratch(name: tuple) -> bool:
    """A Dev trial's scratch namespace or a dbt swap's temporary table, which are dropped while a scan runs."""
    return name[0].startswith("zz_dev_") or name[-1].endswith(("__dbt_tmp", "__dbt_backup"))


def referenced_files(cat) -> tuple[set[str], dict[str, str], list[str]]:
    """Object keys of every data file referenced by any snapshot of any table, each table's folder (bucket key
    prefix) → table name, and the tables and namespaces that were dropped while the scan ran.
    A table or namespace the catalogue calls missing is checked again after a wait against a fresh listing of every
    namespace; that listing also catches a table renamed during the scan (it is read under its new name). More than
    SKIP_CAP such names outside the scratch ones, or one that the fresh listing still holds but cannot be read, stops
    the run before anything is deleted: a 404 may be a failed credential, and skipping a live table would make its
    files look orphaned."""
    keys: set[str] = set()
    folders: dict[str, str] = {}
    seen: set[tuple] = set()
    skipped: set[tuple] = set()

    def scan(identifier: tuple) -> bool:
        found = table_files(cat, identifier)
        if found is None:
            return False
        folders[found[0]] = ".".join(identifier)
        keys.update(found[1])
        seen.add(identifier)
        return True

    first, missing_first = listed_tables(cat)
    for namespace in sorted(missing_first):  # its tables, if it still exists, are in the fresh listing below
        print(json.dumps({"status": "skipped_missing", "name": ".".join(namespace)}), flush=True)
    for identifier in sorted(first):
        if not scan(identifier):
            skipped.add(identifier)
            print(json.dumps({"status": "skipped_missing", "name": ".".join(identifier)}), flush=True)
    time.sleep(RECHECK_SECONDS)
    again, missing_again = listed_tables(cat)
    live_missing = sorted(".".join(n) for n in missing_again if not scratch(n))
    if live_missing:  # a namespace that answers 404 twice may hold live tables (a credential failure looks the same)
        raise RuntimeError(f"namespaces {live_missing} cannot be listed; nothing is deleted")
    for identifier in sorted(again - seen):  # skipped ones still listed, and tables created or renamed meanwhile
        if not scan(identifier):
            if scratch(identifier):  # a dbt swap's temporary table dropped after the listing
                skipped.add(identifier)
                continue
            raise RuntimeError(f"{'.'.join(identifier)} is listed but cannot be loaded; nothing is deleted")
    gone = sorted(".".join(n) for n in skipped - again - seen if not scratch(n))
    if len(gone) > SKIP_CAP:
        raise RuntimeError(
            f"{len(gone)} tables or namespaces went missing during the scan ({gone[:5]} ...); a 404 "
            "may be a failed credential: nothing is deleted"
        )
    return keys, folders, sorted(".".join(n) for n in (skipped - seen) | missing_again)


def options(argv: list[str] | None) -> argparse.Namespace:
    """The command's options; --delete needs at least MIN_DELETE_AGE_HOURS of age."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-age-hours", type=float, default=48)
    # Raise only for an approved clean-up that is expected to orphan most of a prefix (#835).
    parser.add_argument("--max-share", type=float, default=MAX_ORPHAN_SHARE)
    parser.add_argument("--delete", action="store_true")
    parser.add_argument("--approve", default="")  # the code the report names for exactly this list
    args = parser.parse_args(argv)
    if args.delete and args.min_age_hours < MIN_DELETE_AGE_HOURS:
        parser.error(f"--delete needs --min-age-hours >= {MIN_DELETE_AGE_HOURS}")
    return args


def listed_orphans(
    client: Any, bucket: str, keys: set[str], cutoff: datetime
) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    """The files no snapshot references and older than the cutoff, the younger ones skipped, and the bytes per layer."""
    orphans: list[dict[str, Any]] = []
    young = 0
    scanned: dict[str, int] = dict.fromkeys(LAYERS, 0)
    for prefix in LAYERS:
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                scanned[prefix] += int(obj["Size"])
                if obj["Key"] in keys or not obj["Key"].endswith(".parquet"):
                    continue
                if obj["LastModified"] > cutoff:
                    young += 1
                    continue
                orphans.append({"key": obj["Key"], "bytes": int(obj["Size"])})
    return orphans, young, scanned


def orphan_shares(orphans: list[dict[str, Any]], scanned: dict[str, int]) -> dict[str, float]:
    """The share of each layer's bytes that are orphans, for the layers that hold any bytes."""
    return {
        prefix: round(sum(o["bytes"] for o in orphans if o["key"].startswith(prefix)) / scanned[prefix], 3)
        for prefix in LAYERS
        if scanned[prefix]
    }


def over_share(orphan_share: dict[str, float], max_share: float) -> str:
    """The first layer whose orphans are more than max_share of its bytes; empty when no layer is."""
    for prefix, share in orphan_share.items():
        if share > max_share:
            return prefix.rstrip("/")
    return ""


def stop_line(layer: str, max_share: float) -> str:
    """The line that says why the clean-up of a layer is stopped."""
    limit = "half" if max_share == MAX_ORPHAN_SHARE else f"{round(max_share * 100)} percent"
    return f"stopped: more than {limit} of {layer}"


def delete_orphans(client: Any, bucket: str, orphans: list[dict[str, Any]]) -> int:
    """Deletes the orphan files, 1000 at a time; the number deleted."""
    for start in range(0, len(orphans), 1000):
        batch = orphans[start : start + 1000]
        response = client.delete_objects(
            Bucket=bucket, Delete={"Objects": [{"Key": o["key"]} for o in batch], "Quiet": True}
        )
        if response.get("Errors"):
            raise RuntimeError(f"delete failed: {response['Errors'][:3]}")
    return len(orphans)


def top_folders(orphans: list[dict[str, Any]], folders: dict[str, str], keys: set[str]) -> dict[str, list[int]]:
    """The folders of the orphans with their number of files and bytes: the 15 with most bytes."""
    # Loaders write Bronze and Silver data files outside their table's location, so a folder is live when any
    # snapshot references a file in it, not only when a table's location matches it (#3583).
    referenced_folders = {"/".join(key.split("/")[:3]) for key in keys}
    by_folder: dict[str, list[int]] = {}
    for orphan in orphans:
        folder = "/".join(orphan["key"].split("/")[:3])
        live = [name for path, name in folders.items() if path.startswith(folder) or folder.startswith(path)]
        if live:
            label = ", ".join(live[:3])
        elif folder in referenced_folders:
            label = "live files: superseded versions"
        else:
            label = "no referenced file: dropped"
        name = f"{folder} ({label})"
        by_folder.setdefault(name, [0, 0])
        by_folder[name][0] += 1
        by_folder[name][1] += orphan["bytes"]
    return dict(sorted(by_folder.items(), key=lambda kv: -kv[1][1])[:15])


def listing(orphans: list[dict[str, Any]]) -> str:
    """What the list holds, in words: its number of files and its size."""
    total = sum(o["bytes"] for o in orphans)
    return f"{len(orphans)} files, {total / 1e9:.1f} GB"


def publish(result: dict[str, Any], orphans: list[dict[str, Any]], warning: bool) -> None:
    """Annotates the run and writes the result with the orphan files to orphan-files.json."""
    annotate("warning" if warning else "notice", "orphan files", result)
    output = Path(os.environ.get("OPS_OUTPUT_DIR", ".")) / "orphan-files.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({**result, "orphans": orphans}, indent=2))


def main(argv: list[str] | None = None) -> int:
    args = options(argv)
    client, bucket = s3(), req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    if args.delete and (copies := open_copies()):  # a dropped table can only come back while its files are there
        annotate("notice", "orphan files kept", {"open_copies": copies, "note": "only listed, nothing is deleted"})
        args.delete = False
    keys, folders, skipped = referenced_files(catalog())
    cutoff = datetime.now(UTC) - timedelta(hours=args.min_age_hours)
    orphans, young, scanned = listed_orphans(client, bucket, keys, cutoff)
    orphan_share = orphan_shares(orphans, scanned)
    approved = gate([o["key"] for o in orphans], listing(orphans), args.approve, args.delete)
    # A share this high suggests the catalog scan missed tables, not real orphans: nothing is deleted, and the
    # folders are still reported (below) so the refusal can be explained.
    layer = over_share(orphan_share, args.max_share) if args.delete else ""
    if layer:
        print(stop_line(layer, args.max_share))
    deleted = delete_orphans(client, bucket, orphans) if args.delete and approved and not layer else 0
    result = {
        "referenced_files": len(keys),
        "skipped_missing": skipped,
        "orphans": len(orphans),
        "orphan_gb": round(sum(o["bytes"] for o in orphans) / 1e9, 3),
        "skipped_younger_than_min_age": young,
        "orphan_share_by_prefix": orphan_share,
        "deleted": deleted,
        "top_folders": top_folders(orphans, folders, keys),
    }
    if layer:
        result["refused"] = f"orphan share above --max-share {args.max_share}: nothing deleted"
    publish(result, orphans, bool(layer))
    if layer:  # the run stays red: a refused clean-up needs a look
        raise RuntimeError(f"refusing to delete: orphan share per prefix {orphan_share} above {args.max_share}")
    return 0


def run(argv=None) -> int:
    """main() with any failure published as an annotation (nothing silent)."""
    try:
        return main(argv)
    except Exception:
        annotate("error", "orphan files failed", {"traceback": traceback.format_exc()[-3000:]})
        raise


if __name__ == "__main__":
    raise SystemExit(run())
