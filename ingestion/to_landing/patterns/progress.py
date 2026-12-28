"""How far a first load is (FETCH-010), kept in _control/state/parts_<source>.json of the bucket of the lakehouse."""

from __future__ import annotations

from collections.abc import Iterable
import json
from typing import Any

from ingestion.common.r2 import req, s3

STATE = "_control/state/parts_{source}.json"


def begin(source: str, listed: list[str], stored: Iterable[str]) -> list[str]:
    """The listed parts that are not stored, in the order of the list; prints "gus_bdl: 2,023 planned"."""
    held = set(stored)
    left = [name for name in listed if name not in held]
    print(f"{source}: {len(left):,} planned")
    return left


def end(source: str, listed: list[str], before: Iterable[str], after: Iterable[str]) -> int:
    """Keeps {"source": ..., "parts": {"stored": 400, "of": 2423}, "missing": [names], "complete": ...} and prints
    "gus_bdl: 400 of 2,423 parts stored". "complete" stays as it was, "" when there was none.
    1 with "failed: no part stored in this run" when parts are missing and none of them came since `before`, else 0."""
    held_before, held_after = set(before), set(after)
    missing = [name for name in listed if name not in held_after]
    came = [name for name in listed if name in held_after and name not in held_before]
    record = {
        "source": source,
        "parts": {"stored": len(listed) - len(missing), "of": len(listed)},
        "missing": missing,
        "complete": state(source).get("complete", ""),
    }
    client = s3()
    client.put_object(
        Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"),
        Key=STATE.format(source=source),
        Body=json.dumps(record, separators=(",", ":")).encode(),
        ContentType="application/json",
    )
    print(f"{source}: {record['parts']['stored']:,} of {len(listed):,} parts stored")
    if missing and not came:
        print("failed: no part stored in this run")
        return 1
    return 0


def state(source: str) -> dict[str, Any]:
    """The kept file, {} when there is none."""
    client = s3()
    try:
        body = client.get_object(Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key=STATE.format(source=source))
    except client.exceptions.NoSuchKey:
        return {}
    return json.loads(body["Body"].read())
