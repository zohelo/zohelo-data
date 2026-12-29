"""Refused files still open for a source, kept in its state file (LOAD-002).

The state file ``_control/state/refused/<source>.json`` of the lakehouse bucket holds, for each item, the newest
refused file that no later good file of the item has replaced. Without an open file the state is "good".
"""

from __future__ import annotations

import json
import os
from typing import Any

import botocore.exceptions

from ingestion.common.r2 import s3

FILE = "_control/state/refused/{source}.json"
_MISSING = {"404", "NoSuchKey", "NotFound"}


def _bucket() -> str:
    """The bucket of the lakehouse, where the state files lie."""
    return os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]


def read_state(source: str) -> dict[str, Any]:
    """The state file of a source; without one, a good state with no open file."""

    try:
        body = s3().get_object(Bucket=_bucket(), Key=FILE.format(source=source))["Body"].read()
    except botocore.exceptions.ClientError as exc:
        if str(exc.response.get("Error", {}).get("Code", "")) not in _MISSING:
            raise
        return {"source": source, "state": "good", "reason": "", "files": []}
    state: dict[str, Any] = json.loads(body)
    return state


def write_state(source: str, files: list[dict[str, str]]) -> None:
    """Write the state file of a source: late with its open files, or good with none."""

    state = {
        "source": source,
        "state": "late" if files else "good",
        "reason": "newest file refused" if files else "",
        "files": files,
    }
    s3().put_object(
        Bucket=_bucket(),
        Key=FILE.format(source=source),
        Body=json.dumps(state, separators=(",", ":")).encode("utf-8"),
        ContentType="application/json",
    )


def add(source: str, entries: list[dict[str, str]]) -> None:
    """Record refusals (item, file, reason, date); the newest refused file of an item replaces its entry."""
    files = {entry["item"]: entry for entry in read_state(source)["files"]}
    for entry in entries:
        files[entry["item"]] = entry
    write_state(source, list(files.values()))


def clear(source: str, items: set[str]) -> None:
    """Take away the open refusals of these items, as a good file of each has loaded."""
    files = read_state(source)["files"]
    kept = [entry for entry in files if entry["item"] not in items]
    if len(kept) != len(files):
        write_state(source, kept)
