"""Entity tables: Bronze and Silver tables that hold exactly one file set per source entity (design #875).

An entity is one unit the source publishes as a whole (an Eurostat dataset, a GUS BDL
subgroup). Each table is partitioned by its entity column, catalog compaction is off for it,
and every data file is named ``<recipe>.parquet`` (the Landing SHA-256, or for derived files a
digest of their inputs), so the table's file list alone tells what it holds:

- ``state``: entity -> {recipes, rows, bytes}, from table metadata only (no data is read);
- ``replace``: a new version replaces the entity's partition: one transaction drops the
  entity's files from the file list and appends the new ones. Nothing is read or rewritten
  row by row, a rerun is a no-op, and duplicates cannot arise;
- entities that left the source stay and are reported (``completeness``: ``not_in_landing``);
- ``configure``: compaction off and one snapshot kept (owner policy #822), per table.
"""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import time
from typing import Any

from pyiceberg.exceptions import CommitFailedException, ValidationException
from pyiceberg.expressions import In
from pyiceberg.io.pyarrow import parquet_file_to_data_file
import requests

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import req

CHUNK = 200  # entities per commit: one catalog commit per chunk keeps commits few and small
# The catalog's own hourly expiry stays off (D57): `ops/expire_snapshots --apply` applies this policy weekly.
SNAPSHOT_POLICY = {"state": "disabled", "min_snapshots_to_keep": 1, "max_snapshot_age": "1h"}


def recipe_of(path: str) -> str:
    """The recipe (file name without extension) of a data file."""
    return Path(path).name.removesuffix(".parquet")


def state(table, entity_column: str) -> dict[str, dict[str, Any]]:
    """Entity -> {"recipes": set, "rows": int, "bytes": int, "paths": list}, from metadata only."""
    out: dict[str, dict[str, Any]] = defaultdict(lambda: {"recipes": set(), "rows": 0, "bytes": 0, "paths": []})
    if table.current_snapshot() is None:
        return {}
    files = table.inspect.files()
    for path, rows, size, partition in zip(  # noqa: B905 - columns of one arrow table
        files.column("file_path").to_pylist(),
        files.column("record_count").to_pylist(),
        files.column("file_size_in_bytes").to_pylist(),
        files.column("partition").to_pylist(),
    ):
        item = out[(partition or {}).get(entity_column)]
        item["recipes"].add(recipe_of(path))
        item["rows"] += rows
        item["bytes"] += size
        item["paths"].append(path)
    return dict(out)


FOOTER_THREADS = 8  # Parquet footers read at once (R2 throttles larger bursts); they were read one by one


def _data_files(table, uris: list[str], stats_columns: list[str]):
    """Iceberg data-file entries from the files' Parquet footers, read in parallel; a transient
    storage error on one footer is retried (a timeout crashed a 4,300-file DBW load, 24 Oct)."""
    from concurrent.futures import ThreadPoolExecutor

    stats = {f"write.metadata.metrics.column.{c}": "full" for c in stats_columns}
    metadata = table.metadata.model_copy(update={"properties": {**table.metadata.properties, **stats}})

    def one(uri: str):
        return bf.retry(lambda: parquet_file_to_data_file(table.io, metadata, uri), "parquet_footer")

    with ThreadPoolExecutor(max_workers=FOOTER_THREADS) as pool:
        return list(pool.map(one, uris))


# Phases of a replace (seconds, summed over its chunks and attempts; Gold P4 #3665, the commit-bound Eurostat load):
# load: the table's metadata from the catalog; state: its file list (manifest list and every manifest); footers: the
# new files' Parquet footers; delete: the files of the replaced entities dropped (manifests read, then the delete
# snapshot's manifests and manifest list written); append: the new files' manifest and manifest list written;
# catalog: the commit request (with PyIceberg's own retries after a conflict); recheck: the next attempt's reload and
# file list after a commit, which finds nothing left to do; verify: the table reloaded once more, its file list checked
# and its manifests counted; retry_wait: pauses before an attempt is repeated.
PHASES = ("load", "state", "footers", "delete", "append", "catalog", "recheck", "verify", "retry_wait")


def replace(
    cat,
    table_id: tuple[str, str],
    entity_column: str,
    wanted: dict[str, list[str]],
    stats_columns: list[str],
    operation: str,
    chunk_size: int = CHUNK,
) -> dict[str, Any]:
    """Make each entity in ``wanted`` hold exactly the given file URIs (an empty list removes it).

    Entities already holding exactly those files are skipped, so a rerun, or a retry after a
    lost commit response, changes nothing. Returns counts of entities replaced and skipped, the
    commits made, the seconds by phase (PHASES), and the data files the commits added and deleted
    (from their snapshot summaries) and the manifests the table held after the last commit."""
    replaced = skipped = commits = attempts = added = deleted = 0
    manifests: int | None = None
    seconds = dict.fromkeys(PHASES, 0.0)

    def timed(phase: str, started: float) -> float:
        now = time.monotonic()
        seconds[phase] += now - started
        return now

    entities = sorted(wanted)
    for start in range(0, len(entities), chunk_size):
        chunk = entities[start : start + chunk_size]
        first = None
        recheck = False  # the attempt after a commit only finds that nothing is left to do
        for attempt in range(len(bf.RETRY_DELAYS) + 1):
            mark = time.monotonic()
            table = bf.retry(lambda: cat.load_table(table_id), "load_table")
            mark = timed("recheck" if recheck else "load", mark)
            held = state(table, entity_column)
            mark = timed("recheck" if recheck else "state", mark)
            todo = [e for e in chunk if set(held.get(e, {}).get("paths", [])) != set(wanted[e])]
            first = todo if first is None else first
            if not todo:
                break
            files = _data_files(table, [u for e in todo for u in wanted[e]], stats_columns)
            mark = timed("footers", mark)
            gone = [e for e in todo if e in held]
            before = {s.snapshot_id for s in table.metadata.snapshots}
            attempts += 1
            try:
                # the context manager's work in steps, to time them: it commits on a clean exit only, as here
                tx = table.transaction()
                if gone:
                    tx.delete(In(entity_column, gone))
                mark = timed("delete", mark)
                if files:
                    with tx.update_snapshot(snapshot_properties={"zohelo.operation": operation}).fast_append() as add:
                        for data_file in files:
                            add.append_data_file(data_file)
                mark = timed("append", mark)
                committed = tx.commit_transaction()
                mark = timed("catalog", mark)
            except Exception as exc:  # a lost response or a lost race is re-checked against the table
                timed("catalog", mark)  # the unfinished step of an attempt that raised is counted as catalog
                # ValidationException: after a commit conflict PyIceberg retries by itself and first checks that no
                # files matching the delete were added since the attempt began. Files of these entities committed in
                # between (this attempt's own commit answered as a conflict, or another writer's) fail that check
                # (eurostat gold.observations, run 45731403788, #3216). The retried commit is not sent, so the next
                # attempt reloads the table, skips entities already as intended, and the state check below decides.
                retryable = bf.transient(exc) or isinstance(exc, (CommitFailedException, ValidationException))
                if not retryable or attempt == len(bf.RETRY_DELAYS):
                    raise
                status = {"status": "commit_retry", "table": ".".join(table_id), "attempt": attempt + 1}
                print(json.dumps({**status, "error": type(exc).__name__}), flush=True)  # in the job log
                mark = time.monotonic()
                time.sleep(bf.RETRY_DELAYS[attempt])
                timed("retry_wait", mark)
                continue
            commits += 1
            recheck = True
            for snapshot in committed.metadata.snapshots:
                if snapshot.snapshot_id not in before and snapshot.summary is not None:
                    added += int(snapshot.summary.get("added-data-files") or 0)
                    deleted += int(snapshot.summary.get("deleted-data-files") or 0)
        mark = time.monotonic()
        verified = bf.retry(lambda: cat.load_table(table_id), "load_table")
        held = state(verified, entity_column)
        wrong = [e for e in chunk if set(held.get(e, {}).get("paths", [])) != set(wanted[e])]
        if wrong:
            raise RuntimeError(f"{'.'.join(table_id)}: entities not as intended after commit: {wrong[:5]}")
        if first and verified.current_snapshot() is not None:
            try:  # a measure only (one small read): a failed read leaves it unknown and never stops a load
                manifests = len(verified.current_snapshot().manifests(verified.io))
            except Exception:
                manifests = None
        timed("verify", mark)
        replaced += len(first)
        skipped += len(chunk) - len(first)
    return {
        "replaced": replaced,
        "skipped": skipped,
        "commits": commits,
        "attempts": attempts,
        "seconds": seconds,
        "data_files_added": added,
        "data_files_deleted": deleted,
        "manifests": manifests,
    }


def configure(table_id: tuple[str, str]) -> dict[str, Any]:
    """Per-table maintenance: compaction off (file names are the checkpoint) and no catalog-side snapshot expiry (D57).

    The catalog-wide setting (ops/catalog_maintenance --apply) already has compaction off; this
    per-table setting is a second guard, so a Cloudflare API that does not answer is retried and
    then reported as a warning, never a reason to stop a load."""
    from ingestion.common.report import annotate

    if req("STORAGE_LAKEHOUSE_CATALOG_URL").startswith("http://"):  # the temporary store of the proofs has no such API
        return {}
    problem = ""
    for attempt in range(4):
        try:
            url = (
                f"https://api.cloudflare.com/client/v4/accounts/{req('PLATFORM_ACCOUNT_ID')}/r2-catalog/"
                f"{req('STORAGE_LAKEHOUSE_BUCKET_NAME')}/namespaces/{table_id[0]}/tables/{table_id[1]}/maintenance-configs"
            )
            headers = {"Authorization": f"Bearer {req('STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN')}"}
            body = {"compaction": {"state": "disabled"}, "snapshot_expiration": SNAPSHOT_POLICY}
            response = requests.post(url, headers=headers, json=body, timeout=60)
            if response.status_code == 200:
                return response.json().get("result") or {}
            problem = f"{response.status_code} {response.text[:300]}"
        except (requests.RequestException, RuntimeError) as exc:  # RuntimeError: a missing setting (req)
            problem = f"{type(exc).__name__}: {str(exc)[:200]}"
        if attempt < 3:
            time.sleep(10 * (attempt + 1))
    annotate("warning", f"maintenance config of {'.'.join(table_id)} not set", {"error": problem})
    return {}


def completeness(
    expected: dict[str, str],
    bronze: dict[str, dict[str, Any]],
    silver: dict[str, dict[str, Any]],
    expected_silver: dict[str, str],
) -> dict[str, Any]:
    """Layer against the layer below, per entity, from metadata (design #875).

    ``expected``: entity -> recipe of its newest Landing version (what Bronze must hold);
    ``expected_silver``: entity -> the Silver recipe the current model makes from it
    (``<recipe>.<model>``). An entity is complete in a layer when it holds exactly that one file."""

    def pct(n: int, d: int) -> float:
        return round(100.0 * n / d, 2) if d else 100.0

    bronze_ok = {e for e, r in expected.items() if bronze.get(e, {}).get("recipes") == {r}}
    silver_ok = {e for e in bronze_ok if silver.get(e, {}).get("recipes") == {expected_silver.get(e)}}
    extra_bronze = sorted(set(bronze) - set(expected))
    multi = {e for e, s in bronze.items() if len(s.get("paths", [])) > 1}
    multi |= {e for e, s in silver.items() if len(s.get("paths", [])) > 1}
    return {
        "entities": len(expected),
        "bronze_complete": len(bronze_ok),
        "bronze_pct": pct(len(bronze_ok), len(expected)),
        "silver_complete": len(silver_ok),
        "silver_pct": pct(len(silver_ok), len(bronze_ok)),
        "bronze_rows": sum(bronze[e]["rows"] for e in bronze_ok),
        "silver_rows": sum(silver[e]["rows"] for e in silver_ok),
        "bronze_missing_sample": sorted(set(expected) - bronze_ok)[:10],
        "silver_missing_sample": sorted(bronze_ok - silver_ok)[:10],
        "not_in_landing": len(extra_bronze),
        "entities_with_several_files": len(multi),
    }
