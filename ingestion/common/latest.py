"""Latest version only in Bronze (owner data policy #822/#845, 16 Oct 2026).

Bronze, Silver and Gold hold only the latest version of every source entity; superseded
versions live only in the Landing Archive. Bronze loaders append each new Landing file;
``prune`` then removes, from every Bronze table of the source, the rows of Landing files that
are no longer the latest version of their entity.

Latest is decided from the Landing receipts (``r2.landing_objects``, which include files
already moved to the Archive): per (area, entity), the files of the newest download are kept.
Only sources declaring ``bronze_latest_only: true`` are pruned after their loads (the small
sources; Eurostat and GUS BDL replace whole entities instead, #875). Files a table holds but the
receipts do not know are kept and reported, never deleted. A file whose bytes are the latest
of another entity is kept too (identical bytes can sit under several entities).
"""

from __future__ import annotations

import contextlib
from typing import Any

import pyarrow.compute as pc
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.expressions import And, EqualTo, In

from ingestion.common.bronze_files import SHA_RE, SOURCE_TABLES, loaded_hashes, read_columns, retry
from ingestion.common.r2 import catalog, landing_objects, req, s3
from ingestion.common.report import annotate

CHUNK = 300  # raw SHA-256 values per delete commit


def _latest_by_entity(
    meta: dict[str, dict[str, Any]], only: set[str] | None = None
) -> dict[tuple[str, str], tuple[str, set[str]]]:
    """Newest ingest stamp and its SHA-256 digests per (area, entity), optionally limited to ``only``."""
    best: dict[tuple[str, str], tuple[str, set[str]]] = {}
    for digest, item in meta.items():
        if only is not None and digest not in only:
            continue
        paths = item.get("snapshot_paths")
        if not isinstance(paths, list):
            continue
        for path in paths:
            key = (path["area"], path["entity"])
            ingested = path["ingested"]
            held = best.get(key)
            if held is None or ingested > held[0]:
                best[key] = (ingested, {digest})
            elif ingested == held[0]:
                held[1].add(digest)
    return best


def keep_digests(meta: dict[str, dict[str, Any]], held: set[str] | None = None) -> set[str]:
    """SHA-256 of every file of the newest download of each (area, entity) in the snapshot layout.

    Newest = latest ingest stamp (YYYYMMDDTHHMMSSZ, sortable). Version tokens are not compared:
    their shapes differ between sources and even within one (Last-Modified vs download time,
    "noversion", sanitized hashes). Files of one ingest (parts) are all kept. When ``held`` is
    given, only the files that table holds are considered, so a refused newest file keeps the
    previous version."""
    best = _latest_by_entity(meta, held)
    return set().union(*(digests for _, digests in best.values())) if best else set()


def _kept_older(meta: dict[str, dict[str, Any]], held: set[str]) -> dict[tuple[str, str], str]:
    """(area, entity) -> ingest stamp of the kept version when a newer download exists but is not held."""
    newest = _latest_by_entity(meta)
    present = _latest_by_entity(meta, held)
    return {key: stamp for key, (stamp, _) in present.items() if stamp < newest[key][0]}


def _format_day(ingested: str) -> str:
    """ISO calendar date (YYYY-MM-DD) from an ingest stamp (YYYYMMDDTHHMMSSZ)."""
    return f"{ingested[:4]}-{ingested[4:6]}-{ingested[6:8]}"


def superseded_rows(table, hashes: set[str]) -> int:
    """Rows of the superseded files the table holds in files named after them (compacted files not counted)."""
    if table.current_snapshot() is None or not hashes:
        return 0
    files = table.inspect.data_files()
    total = 0
    for path, count in zip(
        files.column("file_path").to_pylist(), files.column("record_count").to_pylist(), strict=True
    ):
        if path.rsplit("/", 1)[-1].split(".", 1)[0] in hashes:
            total += int(count)
    return total


def nonempty_hashes(table, hashes: set[str]) -> set[str]:
    """Those of these hashes that some data file with rows holds: a file with rows named after the hash, or a file
    with another name (compacted) whose raw_sha256 values include it."""
    if not hashes:
        return set()
    files = table.inspect.data_files()
    found: set[str] = set()
    for path, count in zip(
        files.column("file_path").to_pylist(), files.column("record_count").to_pylist(), strict=True
    ):
        if int(count) == 0:
            continue
        stem = path.rsplit("/", 1)[-1].split(".", 1)[0]
        if stem in hashes:
            found.add(stem)
        elif not SHA_RE.fullmatch(stem):
            found |= set(pc.unique(read_columns(table, path, ["raw_sha256"]).column("raw_sha256")).to_pylist()) & hashes
    return found


def partition_groups(table, hashes: list[str]) -> list[tuple[dict[str, Any], list[str]]]:
    """Superseded hashes grouped by the identity-partition values of the files that hold them.

    A delete scoped to one partition reads and rewrites only that partition's files: an unscoped
    delete of hundreds of hashes made pyiceberg read compacted files across the whole table and
    the runner was killed (Eurostat, 16 Oct). A file named after a hash holds that hash; a file
    with another name (written by catalog compaction before it was switched off, #875) is read
    for its raw_sha256 values, and every compacted file lies in one partition, so its hashes are
    deleted in that partition (NBP kept one superseded file only in a compacted file, 22 Oct).
    Hashes found in no file form one group without partition values."""
    spec, schema = table.spec(), table.schema()
    columns = {f.name: schema.find_field(f.source_id).name for f in spec.fields if str(f.transform) == "identity"}
    wanted: set[str] = set(hashes)
    where: dict[str, set[tuple]] = {}
    files = table.inspect.data_files()
    compacted = []
    for path, partition in zip(
        files.column("file_path").to_pylist(), files.column("partition").to_pylist(), strict=True
    ):
        # a null partition value cannot scope a delete (EqualTo(col, None)); such files count as unpartitioned
        key = tuple(sorted((columns[k], v) for k, v in (partition or {}).items() if k in columns and v is not None))
        stem = path.rsplit("/", 1)[-1].split(".", 1)[0]
        if stem in wanted:
            where.setdefault(stem, set()).add(key)
        elif not SHA_RE.fullmatch(stem):
            compacted.append((path, key))
    for path, key in compacted:
        found = set(pc.unique(read_columns(table, path, ["raw_sha256"]).column("raw_sha256")).to_pylist())
        for digest in found & wanted:
            where.setdefault(digest, set()).add(key)
    groups: dict[tuple, list[str]] = {}
    for digest in hashes:
        for key in where.get(digest) or {()}:
            groups.setdefault(key, []).append(digest)
    return [(dict(key), sorted(group)) for key, group in groups.items()]


def empty_files(table, hashes: list[str]) -> dict[str, list[str]]:
    """Paths of the 0-row data files named after these hashes, by hash.

    A Landing file with no records (a list with no entries) is loaded as a Bronze file with 0 rows and, in a table
    partitioned by entity, no partition value. ``remove`` scopes its row deletes to a partition, so such a file was
    skipped (an unscoped delete would read the whole table); it is removed from the file list instead (``drop_files``).
    (A row-filter delete does drop a 0-row file in a manifest it reads, whatever the file's partition: PyIceberg's
    strict metrics evaluator counts no rows as all rows matching. That reaches only files that share a manifest with
    the scoped partition's files, so it cannot be relied on; Dev trial #3169.)"""
    wanted, out = set(hashes), {}
    if table.current_snapshot() is None or not wanted:
        return out
    files = table.inspect.data_files()
    for path, count in zip(
        files.column("file_path").to_pylist(), files.column("record_count").to_pylist(), strict=True
    ):
        stem = path.rsplit("/", 1)[-1].split(".", 1)[0]
        if stem in wanted and int(count) == 0:
            out.setdefault(stem, []).append(path)
    return out


def drop_files(cat, table_id: tuple[str, str], paths: set[str]) -> None:
    """Remove these 0-row data files from the table's file list in one commit (an OVERWRITE snapshot that adds
    nothing); rows of other files are untouched. A path that is no longer listed is ignored, so a retry after a lost
    commit response does nothing twice."""

    def commit() -> None:
        table = cat.load_table(table_id)
        snapshot = table.current_snapshot()
        if snapshot is None:
            return
        found = [
            entry.data_file
            for manifest in snapshot.manifests(table.io)
            for entry in manifest.fetch_manifest_entry(table.io, discard_deleted=True)
            if entry.data_file.file_path in paths and entry.data_file.record_count == 0
        ]
        if not found:
            return
        with (
            table.transaction() as tx,
            tx.update_snapshot(
                snapshot_properties={"zohelo.operation": "bronze-latest-only-empty-files"}
            ).overwrite() as overwrite,
        ):
            for data_file in found:
                overwrite.delete_data_file(data_file)

    retry(commit, f"prune empty files {'.'.join(table_id)}")


def remove(cat, table_id: tuple[str, str], table, hashes: list[str]) -> int:
    """Delete the rows of these Landing files, one partition at a time, in chunks; returns the count removed.

    0-row files of these hashes are removed by dropping them from the file list (#3169: four empty predecessors of
    nfz_contracts lists were skipped on every run and failed bronze.verify). Other hashes found in no
    partitioned file of a partitioned table are skipped (an unscoped delete reads the table whole); they stay
    listed as superseded."""
    removed: set[str] = set()
    empty = empty_files(table, hashes)
    if empty:
        also_rows = nonempty_hashes(table, set(empty))  # their rows elsewhere are deleted below as before
        drop_files(cat, table_id, {p for paths in empty.values() for p in paths})
        removed.update(empty)
        hashes = [h for h in hashes if h not in empty or h in also_rows]
        table = retry(lambda: cat.load_table(table_id), f"load {'.'.join(table_id)}")
    partitioned = bool(table.spec().fields)
    for values, group in partition_groups(table, hashes):
        if partitioned and not values:
            continue
        removed.update(group)
        for start in range(0, len(group), CHUNK):
            condition = In("raw_sha256", group[start : start + CHUNK])
            for column, value in values.items():
                condition = And(EqualTo(column, value), condition)
            retry(lambda condition=condition: cat.load_table(table_id).delete(condition), f"prune {'.'.join(table_id)}")
    return len(removed)


def prune(source: str, apply: bool) -> dict[str, Any]:
    """Per Bronze table of the source: files held, superseded, unknown; with apply, delete the superseded rows."""
    meta = landing_objects(s3(), req("STORAGE_LANDING_BUCKET_NAME"), source)
    # Only snapshot-layout files can be superseded; content-addressed files of the earlier layout
    # have no entity or version, so they are kept and reported.
    known = {d for d, item in meta.items() if item.get("snapshot_paths")}
    newest = keep_digests(meta)
    cat = catalog()
    report: dict[str, Any] = {}
    for table_id in SOURCE_TABLES[source][0]:
        name = ".".join(table_id)
        with contextlib.suppress(NoSuchTableError):
            table = retry(lambda table_id=table_id: cat.load_table(table_id), f"load {name}")
            held = loaded_hashes(table)
            keep = keep_digests(meta, held)
            old = sorted((held & known) - keep)
            for (_, entity), stamp in sorted(_kept_older(meta, held).items()):
                annotate(
                    "warning",
                    f"{source} latest version refused",
                    f"{entity}: newest file refused, version of {_format_day(stamp)} stays",
                )
            entry = {
                "files": len(held),
                "superseded": len(old),
                "superseded_rows_in_named_files": superseded_rows(table, set(old)),
                "unknown_kept": len(held - known),  # not in the receipts, or earlier content-addressed layout
                "kept": len((held & keep) - newest),
            }
            if apply and old:
                entry["removed"] = remove(cat, table_id, table, old)
            report[name] = entry
    return report
