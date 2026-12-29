"""The publishers whose sources wait (OPER-056).

A publisher on hold is a file HOLDS<publisher>.json: {"publisher": "GUS", "since": "2026-12-27", "sources": ["gus_bdl"]}
(written by ingestion/to_landing/patterns/hold.py, FETCH-006). Its sources are not started: the summary of the scheduler
names those whose time came in "on_hold" as {"source", "run", "reason": "publisher on hold"}, which is no failure.
"""

from __future__ import annotations

import json
import os

from ingestion.common.report import annotate

HOLDS = "_control/state/holds/"


def on_hold() -> dict[str, str]:
    """Each source on hold and its publisher; none when the storage cannot be read (a warning says so)."""
    # Loaded late: the check of the schedules runs without the packages of the storage.
    from botocore.exceptions import BotoCoreError, ClientError

    from ingestion.common.r2 import s3

    try:
        client, bucket = s3(), os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
        listed = client.list_objects_v2(Bucket=bucket, Prefix=HOLDS).get("Contents", [])
        files = [json.loads(client.get_object(Bucket=bucket, Key=item["Key"])["Body"].read()) for item in listed]
        return {source: file["publisher"] for file in files for source in file["sources"]}
    except (BotoCoreError, ClientError, KeyError, RuntimeError, ValueError) as fault:
        annotate("warning", "holds", {"not read": f"{type(fault).__name__}: {fault}"[:200]})
        return {}
