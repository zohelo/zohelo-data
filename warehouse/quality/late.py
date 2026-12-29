"""Late means the publisher has news we do not have, or silence is too long (QUAL-003)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import json
import os
from typing import Any

from ingestion.common import r2, register

FILE = "_control/state/late.json"  # a JSON list of the entries below, in the lakehouse bucket
LANDING_PREFIX = "01_landing"  # the original files, one folder per source system
RECEIPT_END = ".receipt.json"


def state(source: str, newest: str, silence: int, today: str, mark: str = "", dataset: str = "") -> dict[str, Any]:
    """{"source", "dataset", "state", "since", "days", "reason"}; state is "good", "late" or "ended".

    newest and today: "YYYY-MM-DD". since: the day after which the source is late, or the day it ended, else "".
    days: how many days it is late, else 0. mark: what the publisher says, "discontinued 2026-06-30" or
    "replaced by nama_10_x"; a replaced dataset is "ended" and the reason holds the new name."""
    base: dict[str, Any] = {"source": source, "dataset": dataset, "state": "good", "since": "", "days": 0, "reason": ""}
    if mark.startswith("discontinued "):
        return base | {"state": "ended", "since": mark.split(" ", 1)[1], "reason": "discontinued"}
    if mark.startswith("replaced by "):
        return base | {"state": "ended", "reason": mark}
    last_day = date.fromisoformat(newest)
    days = (date.fromisoformat(today) - last_day).days
    if days <= silence:
        return base
    last_ok = last_day + timedelta(days=silence)
    reason = f"no new data for {days} days, the limit is {silence}"
    return base | {"state": "late", "since": last_ok.isoformat(), "days": days - silence, "reason": reason}


def receipt_names(bucket: str, prefix: str) -> list[str]:
    """The names of all objects under the prefix in the bucket, read in pages."""
    client = r2.storage_client()
    names: list[str] = []
    token: dict[str, str] = {}
    while True:
        page = client.list_objects_v2(Bucket=bucket, Prefix=prefix, **token)
        names += [item["Key"] for item in page.get("Contents", [])]
        if not page.get("IsTruncated"):
            return names
        token = {"ContinuationToken": page["NextContinuationToken"]}


def newest_day(source_system: str) -> str | None:
    """The day of the newest receipt of a source in Landing, or None when no receipt is there."""
    names = receipt_names(os.environ["STORAGE_LANDING_BUCKET_NAME"], f"{LANDING_PREFIX}/{source_system}/snapshot/")
    stamps = [
        name.rsplit("__", 1)[1][: -len(RECEIPT_END)] for name in names if name.endswith(RECEIPT_END) and "__" in name
    ]
    if not stamps:
        return None
    newest = max(stamps)
    return f"{newest[:4]}-{newest[4:6]}-{newest[6:8]}"


def entry_states(entry: dict[str, Any], today: str) -> list[dict[str, Any]]:
    """The states of one register entry: its own dataset and each dataset with a publisher mark."""
    source = str(entry["source_system"])
    newest = newest_day(source)
    if newest is None:
        return []
    silence = entry["longest_silence_days"]
    result = [state(source, newest, silence, today)]
    for dataset, mark in (entry.get("publisher_marks") or {}).items():
        result.append(state(source, newest, silence, today, str(mark), str(dataset)))
    return result


def main(today: str = "") -> int:
    """The step quality.late, once a day."""
    day = today or datetime.now(UTC).date().isoformat()
    kept: list[dict[str, Any]] = []
    for entry in register.entries():
        if entry.get("status") != "approved" or not entry.get("source_system"):
            continue
        silence = entry.get("longest_silence_days")
        if not isinstance(silence, int) or silence < 1:
            print(f"no stated silence, left out: {entry.get('id')}")
            continue
        kept += entry_states(entry, day)
    body = json.dumps(kept, separators=(",", ":")).encode("utf-8")
    r2.storage_client().put_object(Bucket=os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"], Key=FILE, Body=body)
    return 0
