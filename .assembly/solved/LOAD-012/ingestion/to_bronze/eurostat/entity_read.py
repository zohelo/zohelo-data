"""Finds the files of the storage that can be loaded, and what is loaded already."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from typing import Any

import botocore.exceptions

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import read_receipt, req, s3

LANDING_DATA_PREFIX = "01_landing/eurostat/snapshot/data/"


def landing_candidates(client, landing_bucket: str) -> list[dict[str, Any]]:
    """The latest Landing version of every dataset (highest source version, then ingest)."""
    keys = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=landing_bucket, Prefix=LANDING_DATA_PREFIX):
        keys += [item["Key"] for item in page.get("Contents", []) if item["Key"].endswith(".receipt.json")]

    def read(key: str) -> dict[str, Any]:
        body = read_receipt(
            client,
            landing_bucket,
            key,
            lambda: bf.retry(lambda: client.get_object(Bucket=landing_bucket, Key=key)["Body"].read(), "read_receipt"),
        )
        receipt = json.loads(body)
        sha, size, obj = receipt.get("sha256"), receipt.get("size_bytes"), receipt.get("object") or {}
        if (
            receipt.get("schema_version") != 2
            or receipt.get("kind") != "eurostat_landing"
            or receipt.get("area") != "data"
            or not isinstance(sha, str)
            or not bf.SHA_RE.fullmatch(sha)
            or type(size) is not int
            or size <= 0
            or obj.get("bucket") != landing_bucket
            or not str(obj.get("key", "")).startswith(LANDING_DATA_PREFIX)
        ):
            raise RuntimeError(f"invalid Eurostat Landing receipt: {key}")
        return {
            "raw_sha256": sha,
            "size": size,
            "receipt_key": key,
            "receipt_bytes": body,
            "data_key": obj["key"],
            "dataset_id": receipt.get("dataset_code"),
            "order": (str(receipt.get("version_token") or ""), str(receipt.get("ingested_at") or "")),
        }

    with ThreadPoolExecutor(max_workers=8) as pool:  # R2 throttles bursts of reads
        receipts = list(pool.map(read, sorted(keys)))
    latest: dict[str, dict[str, Any]] = {}
    for item in receipts:
        held = latest.get(item["dataset_id"])
        if held is None or item["order"] > held["order"]:
            latest[item["dataset_id"]] = item
    return sorted(latest.values(), key=lambda item: item["dataset_id"])


def _existing_bronze(client, bucket: str, key: str, raw_sha256: str) -> bool:
    """A Bronze file of this Landing version is already in R2 (from an earlier load)."""
    try:
        head = client.head_object(Bucket=bucket, Key=key)
    except botocore.exceptions.ClientError as exc:
        if bf._missing(exc):
            return False
        raise
    return (head.get("Metadata") or {}).get("raw-sha256") == raw_sha256


def coverage_rows(p: dict[str, Any]) -> list[dict[str, Any]]:
    """gold.coverage rows: every dataset of the Eurostat inventory vs Landing and the tables."""
    from ingestion.common import coverage
    from ingestion.to_landing.eurostat.extract import CATALOGUE_KEY

    # the inventory as the last landing.inspect read it: every dataset, its version, scope
    body = s3().get_object(Bucket=req("STORAGE_LAKEHOUSE_BUCKET_NAME"), Key=CATALOGUE_KEY)["Body"].read()
    datasets = json.loads(body)["datasets"]
    names = {code: d.get("title") for code, d in datasets.items()}
    published = {code: d["token"] for code, d in datasets.items() if not d.get("excluded") and d.get("token")}
    excluded = {code: d["excluded"] for code, d in datasets.items() if d.get("excluded")}
    return coverage.rows(
        "eurostat",
        names,
        p["expected"],
        p["expected_silver"],
        p["bronze"],
        p["silver"],
        landed=p["landed"],
        published=published,
        rejected=set(p["rejected"]),
        excluded=excluded,
        # a truncated inventory must not turn held datasets into "no longer published"
        catalogue_complete=len(datasets) >= 0.9 * len(p["expected"]),
    )
