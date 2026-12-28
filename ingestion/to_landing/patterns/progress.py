"""How far a first load is (FETCH-010), kept in _control/state/parts_<source>.json of the bucket of the lakehouse."""

from __future__ import annotations

from collections.abc import Iterable
import json
import os
from typing import Any

from ingestion.common import r2

STATE = "_control/state/parts_{source}.json"


def begin(source: str, listed: list[str], stored: Iterable[str]) -> list[str]:
    """The listed parts that are not stored, in the order of the list; prints "gus_bdl: 2,023 planned"."""
    done = set(stored)
    missing = [name for name in listed if name not in done]
    print(f"{source}: {len(missing):,} planned")
    return missing


def end(source: str, listed: list[str], before: Iterable[str], after: Iterable[str]) -> int:
    """Keeps {"source": ..., "parts": {"stored": 400, "of": 2423}, "missing": [names], "complete": ...} and prints
    "gus_bdl: 400 of 2,423 parts stored". "complete" stays as it was, "" when there was none.
    1 with "failed: no part stored in this run" when parts are missing and none of them came since `before`, else 0."""
    before_set, after_set = set(before), set(after)
    missing = [name for name in listed if name not in after_set]
    previous = _read(source)
    complete = previous["complete"] if previous else ""
    record = {
        "source": source,
        "parts": {"stored": len(listed) - len(missing), "of": len(listed)},
        "missing": missing,
        "complete": complete,
    }
    _write(source, record)
    print(f"{source}: {record['parts']['stored']:,} of {len(listed):,} parts stored")
    came = [name for name in listed if name in after_set and name not in before_set]
    if missing and not came:
        print("failed: no part stored in this run")
        return 1
    return 0


def state(source: str) -> dict[str, Any]:
    """The kept file, {} when there is none."""
    return _read(source)


def _bucket() -> str:
    """The name of the bucket of the lakehouse."""
    return os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]


def _read(source: str) -> dict[str, Any]:
    """The kept record of a source, {} when it is not written yet."""
    client = r2.s3()
    key = STATE.format(source=source)
    found = client.list_objects_v2(Bucket=_bucket(), Prefix=key).get("Contents", [])
    if not any(item["Key"] == key for item in found):
        return {}
    body = client.get_object(Bucket=_bucket(), Key=key)["Body"].read()
    return json.loads(body)


def _write(source: str, record: dict[str, Any]) -> None:
    """Keeps the record of a source in its state file."""
    body = json.dumps(record, separators=(",", ":")).encode("utf-8")
    r2.s3().put_object(Bucket=_bucket(), Key=STATE.format(source=source), Body=body)
