"""warehouse.build_parts.times: the time of each build and of each table, kept in the store for the next comparison."""

from __future__ import annotations

import json
import os
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from ingestion.common.r2 import s3
from ingestion.common.report import annotate

STATE = "_control/state/build_times.json"


def keep(tables: dict[str, float], seconds: float, full: bool) -> dict[str, Any]:
    """Shows the time of this build and of each table, keeps it in the store, and returns the build's summary."""
    found = _summary(tables, seconds)
    annotate("notice", "warehouse build times", found)
    try:
        _store(tables, found, full)
    except (BotoCoreError, ClientError) as fault:
        annotate("warning", "warehouse build times not kept", {"error": str(fault)[:300]})
    return found


def _summary(tables: dict[str, float], seconds: float) -> dict[str, Any]:
    """The build's minutes, its number of tables and the slowest table with its minutes."""
    name, top = max(tables.items(), key=lambda item: item[1], default=("none", 0.0))
    return {"minutes": round(seconds / 60), "tables": len(tables), "slowest": f"{name} {round(top / 60, 1)} min"}


def _store(tables: dict[str, float], found: dict[str, Any], full: bool) -> None:
    """Writes the state: this build's summary, whether it was full, and the minutes of each table."""
    client = s3()
    bucket = os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
    each = {**_previous(client, bucket), **{name: round(s / 60, 1) for name, s in tables.items()}}
    state = {**found, "full": full, "each": each}
    client.put_object(Bucket=bucket, Key=STATE, Body=json.dumps(state, separators=(",", ":")))


def _previous(client: Any, bucket: str) -> dict[str, float]:
    """The minutes of each table as the build before kept them; nothing when the store has no state yet."""
    try:
        body = client.get_object(Bucket=bucket, Key=STATE)["Body"].read()
    except client.exceptions.NoSuchKey:
        return {}
    return json.loads(body)["each"]
