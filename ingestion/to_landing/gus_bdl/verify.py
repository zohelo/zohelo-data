"""landing.verify of GUS BDL: every Landing receipt has its file, in Landing or the Archive. No writes."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json

from ingestion.common.r2 import archive_key, archived, get_with_backoff, req, s3
from ingestion.common.report import annotate

PREFIX = "01_landing/gus_bdl/"


def main() -> int:
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    keys = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX):
        keys += [o["Key"] for o in page.get("Contents", [])]
    present = {k for k in keys if not k.endswith(".receipt.json")}
    with ThreadPoolExecutor(max_workers=8) as pool:
        receipts = list(
            pool.map(
                lambda k: json.loads(get_with_backoff(client, bucket, k)),
                [k for k in keys if k.endswith(".receipt.json")],
            )
        )
    stored = archived(client, bucket, "gus_bdl")
    missing = [
        r["object"]["key"]
        for r in receipts
        if r["object"]["key"] not in present
        and stored.get(r["sha256"], {}).get("key") != archive_key("gus_bdl", r["sha256"], r["object"]["key"])
    ]
    summary = {"receipts": len(receipts), "missing_data": len(missing), "missing_sample": missing[:5]}
    annotate("error" if missing else "notice", "gus_bdl landing verify", summary)
    return 1 if missing else 0
