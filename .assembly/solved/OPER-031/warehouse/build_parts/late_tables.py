"""The tables that are late because a table failed (OPER-031), kept in _control/state/late_tables.json."""

from __future__ import annotations

import json
import os

from botocore.exceptions import ClientError

from ingestion.common.r2 import s3

SHARED_LISTS = ("dim_geography", "dim_unit", "dim_source", "dim_indicator", "dim_calendar", "kpi", "kpi_measure")
STATE = "_control/state/late_tables.json"


def late(failed: list[str], made_from: dict[str, list[str]]) -> dict[str, str]:
    """The failed tables and all made from them, with the reason: "own error" or "waits for <table>".

    made_from: each table with the tables it reads directly. All names in the form "silver.x"."""
    children: dict[str, list[str]] = {}
    for table, parents in made_from.items():
        for parent in parents:
            children.setdefault(parent, []).append(table)
    reasons = {table: "own error" for table in failed}
    queue = list(failed)
    while queue:
        parent = queue.pop()
        for child in children.get(parent, []):
            if child not in reasons:
                reasons[child] = f"waits for {parent}"
                queue.append(child)
    return reasons


def stops(failed: list[str]) -> bool:
    """True when a shared list is among the failed tables."""
    return any(table.split(".")[-1] in SHARED_LISTS for table in failed)


def write(tables: dict[str, dict[str, str]]) -> None:
    """Keeps the whole list: table to {"reason": ..., "since": "YYYY-MM-DD"}. An empty list is kept too."""
    body = json.dumps(tables, separators=(",", ":")).encode("utf-8")
    s3().put_object(Bucket=_bucket(), Key=STATE, Body=body)


def read() -> dict[str, dict[str, str]]:
    """The kept list; empty when there is no file."""
    try:
        body = s3().get_object(Bucket=_bucket(), Key=STATE)["Body"].read()
    except ClientError as fault:
        if fault.response["Error"]["Code"] not in ("NoSuchKey", "404"):
            raise
        return {}
    return json.loads(body)


def _bucket() -> str:
    """The bucket of the lakehouse, from the environment of the job."""
    return os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
