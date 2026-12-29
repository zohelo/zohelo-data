"""One source made again from its original files, beside the live tables (OPER-020).

A trial copies the original files of a source into the temporary store of the proofs, builds its silver tables there
and compares them with the live tables. The live tables are not touched, and the copy is gone when the store closes.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path
import time
from typing import Any

from botocore.exceptions import ClientError
import duckdb
import pyarrow as pa
import yaml

from ingestion.common import r2
from ops.alerts import cause
from ops.proof.store import Store

ROOT = Path(__file__).resolve().parents[2]
TIME_SUFFIX = "_at"  # columns of the time of loading: they differ between two builds, so the compare leaves them out
MISSING_CODES = ("404", "NoSuchKey", "NotFound")
ROW_NO = "__row_no"  # the number of a row, added while DuckDB computes the key of each row
FILE = "_control/rebuild_trials.json"  # the kept trials, in the lakehouse bucket


def originals(source: str) -> dict[str, bytes]:
    """Every object of a source's snapshot in Landing, by key; a file that has moved gets its Archive copy."""
    client, bucket = r2.s3(), r2.req("STORAGE_LANDING_BUCKET_NAME")
    prefix = f"01_landing/{source}/snapshot/"
    found = {key: _read(client, bucket, key) for key in _keys_under(client, bucket, prefix)}
    for receipt_key in [key for key in found if key.endswith(".receipt.json")]:
        receipt = json.loads(found[receipt_key])
        target = receipt["object"]["key"]
        if target not in found:
            body = _archived(client, bucket, r2.archive_key(source, receipt["sha256"], target))
            if body is not None:
                found[target] = body
    return found


def live(table: str) -> list[dict[str, Any]]:
    """All rows of a live table."""
    return r2.catalog().load_table(tuple(table.split("."))).scan().to_arrow().to_pylist()


def trial(source: str) -> dict[str, Any]:
    """Rebuilds the silver tables of a source and compares them with the live ones: {"source", "date", "equal",
    "rows", "minutes", "missing"}; missing holds the keys that the rebuilt tables do not have. Nothing live is
    changed."""
    started = time.monotonic()
    tables = r2.sources()[source]["silver"]
    held = originals(source)
    lives = {table: live(table) for table in tables}
    rebuilt = _rebuild(source, held, tables)
    results = {table: _compare(source, table, rebuilt[table], lives[table]) for table in tables}
    return {
        "source": source,
        "date": datetime.now(UTC).date().isoformat(),
        "equal": all(same for same, _ in results.values()),
        "rows": sum(len(lives[table]) for table in tables),
        "minutes": max(1, round((time.monotonic() - started) / 60)),
        "missing": sorted({key for _, keys in results.values() for key in keys}),
    }


def next_source(sources: list[str], done: list[dict[str, Any]]) -> str:
    """The source without a trial first, by the order of the list; otherwise the one tried longest ago."""
    tried = {entry["source"]: entry["date"] for entry in done}
    untried = [name for name in sources if name not in tried]
    if untried:
        return untried[0]
    return min(sources, key=lambda name: tried[name])


def _keys_under(client: Any, bucket: str, prefix: str) -> list[str]:
    """The keys of all objects under a prefix."""
    return [
        item["Key"]
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
        for item in page.get("Contents", [])
    ]


def _read(client: Any, bucket: str, key: str) -> bytes:
    """The bytes of one object."""
    return client.get_object(Bucket=bucket, Key=key)["Body"].read()


def _archived(client: Any, bucket: str, archive: str) -> bytes | None:
    """The bytes of an Archive copy, uncompressed; None when the Archive has no such copy."""
    try:
        client.head_object(Bucket=bucket, Key=archive)
    except ClientError as fault:
        if str(fault.response.get("Error", {}).get("Code")) in MISSING_CODES:
            return None
        raise
    return b"".join(r2.raw_chunks(client, bucket, archive))


def _rebuild(source: str, held: dict[str, bytes], tables: list[str]) -> dict[str, list[dict[str, Any]]]:
    """The silver tables made again in the temporary store from these original files."""
    with Store() as store:
        bucket = r2.req("STORAGE_LANDING_BUCKET_NAME")
        for key, body in held.items():
            store.files.put_object(Bucket=bucket, Key=key, Body=body)
        store.step(source, "bronze.load")
        store.build(*(table.split(".")[1] for table in tables))
        return {table: store.rows(table) for table in tables}


def _compare(
    source: str, table: str, rebuilt: list[dict[str, Any]], live_rows: list[dict[str, Any]]
) -> tuple[bool, list[str]]:
    """Whether the rebuilt rows equal the live rows, and the keys of the live rows that the rebuilt rows lack."""
    expression = _key_columns(source, table)
    rebuilt_keys = set(_keys(rebuilt, expression))
    missing = sorted(key for key in _keys(live_rows, expression) if key not in rebuilt_keys)
    return _without_times(rebuilt) == _without_times(live_rows), missing


def _keys(rows: list[dict[str, Any]], expression: str | None) -> list[str]:
    """The key of each row, in the order of the rows: the values of the named columns, or of the whole row."""
    if expression is None:
        return ["|".join(str(row[name]) for name in sorted(row)) for row in rows]
    names = [name.strip() for name in expression.split(",")]
    if not rows or all(name in rows[0] for name in names):
        return ["|".join(str(row[name]) for name in names) for row in rows]
    return _evaluated(rows, expression)


def _evaluated(rows: list[dict[str, Any]], expression: str) -> list[str]:
    """The key of each row as DuckDB computes the expression of the unique test."""
    table = pa.Table.from_pylist(rows).append_column(ROW_NO, pa.array(range(len(rows))))
    with duckdb.connect() as con:
        con.register("source_rows", table)
        found = con.execute(f"select {ROW_NO}, ({expression}) as key from source_rows").fetchall()
    return [str(key) for _, key in sorted(found)]


def _without_times(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows without the columns of the time of loading, in one order."""
    kept = [{name: value for name, value in row.items() if not name.endswith(TIME_SUFFIX)} for row in rows]
    return sorted(kept, key=lambda row: repr(sorted(row.items())))


def _key_columns(source: str, table: str) -> str | None:
    """The column_name of the unique test of the table's model, or None when there is no such test."""
    model = table.split(".")[1]
    for path in sorted((ROOT / "warehouse" / "models" / "silver" / source).glob("_*.yml")):
        for entry in (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("models", []):
            if entry.get("name") == model:
                return _unique_column(entry)
    return None


def _unique_column(entry: dict[str, Any]) -> str | None:
    """The column_name of the unique test of a model entry, or None."""
    for test in entry.get("data_tests", entry.get("tests", [])):
        arguments = test.get("unique") if isinstance(test, dict) else None
        if isinstance(arguments, dict) and isinstance(arguments.get("column_name"), str):
            return arguments["column_name"]
    return None


def main(today: str = "") -> int:
    """Makes one trial of the source tried longest ago, unless a kept trial is of this quarter; gives 0."""
    today = today or datetime.now(UTC).date().isoformat()
    client, bucket = r2.storage_client(), r2.req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    kept = _kept(client, bucket)
    if any(_quarter(entry["date"]) == _quarter(today) for entry in kept):
        return 0
    candidates = sorted(name for name, entry in r2.sources().items() if "bronze" in entry and "silver" in entry)
    result = trial(next_source(candidates, kept))
    kept.append(result)
    _keep(client, bucket, kept)
    _report(result, today)
    return 0


def _kept(client: Any, bucket: str) -> list[dict[str, Any]]:
    """The kept trials; none yet when the file does not exist."""
    try:
        body = client.get_object(Bucket=bucket, Key=FILE)["Body"].read()
    except ClientError as fault:
        if str(fault.response.get("Error", {}).get("Code")) in MISSING_CODES:
            return []
        raise
    return json.loads(body)


def _keep(client: Any, bucket: str, kept: list[dict[str, Any]]) -> None:
    """Writes the kept trials back to their file."""
    client.put_object(Bucket=bucket, Key=FILE, Body=json.dumps(kept, separators=(",", ":")).encode())


def _quarter(day: str) -> tuple[int, int]:
    """The year and the quarter, 1 to 4, of a date written as YYYY-MM-DD."""
    return int(day[:4]), (int(day[5:7]) - 1) // 3 + 1


def _report(result: dict[str, Any], today: str) -> None:
    """Prints the result of a trial, then closes its alert when equal or raises one with the missing keys."""
    source = result["source"]
    state = "equal" if result["equal"] else "not equal"
    print(f"{source}: {state}, {result['minutes']} minutes, {result['rows']} rows")
    if result["equal"]:
        cause.close_alert(f"rebuild:{source}")
        return
    affected = ", ".join(result["missing"][:20])
    cause.raise_alert(f"rebuild:{source}", f"{source} rebuilt tables differ from the live tables", today, affected)
