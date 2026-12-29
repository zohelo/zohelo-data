"""The storage of Landing: what is there and whether it is whole."""

from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import fnmatch
import hashlib
import json
import os

SOURCE_ID = "eurostat"

LANDING_PREFIX = "01_landing/eurostat/snapshot/data/"


def compact_utc(timestamp: str) -> str:
    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def landing_keys(code: str, token: str, ingested_at: str) -> tuple[str, str]:
    """Data and receipt keys: <prefix><CODE>/<source_version>__<ingested_at>.(tsv.gz|receipt.json)."""
    base = f"{LANDING_PREFIX}{code}/{token}__{compact_utc(ingested_at)}"
    return base + ".tsv.gz", base + ".receipt.json"


def split_name(name: str) -> tuple[str, str, str] | None:
    """'<token>__<ingested>.<ext>' -> (token, ingested, ext) or None."""
    stem, dot, ext = name.partition(".")
    token, sep, ingested = stem.partition("__")
    if not sep or not token or not ingested or not dot:
        return None
    return token, ingested, ext


class R2:
    def __init__(self) -> None:
        from boto3.s3.transfer import TransferConfig

        from ingestion.common.r2 import storage_client

        def env(name: str) -> str:
            value = os.environ.get(name, "").strip()
            if not value:
                raise SystemExit(f"missing R2 configuration: {name}")
            return value

        self.landing = env("STORAGE_LANDING_BUCKET_NAME")
        for name in ("STORAGE_ENDPOINT_URL", "STORAGE_WRITE_ACCESS_KEY", "STORAGE_WRITE_SECRET_KEY"):
            env(name)
        # the shared client: throttled requests (429, SlowDown, ServiceUnavailable) wait and are sent again
        self.client = storage_client(max_pool_connections=32)
        self.transfer = TransferConfig(
            multipart_threshold=64 * 1024 * 1024,
            multipart_chunksize=64 * 1024 * 1024,
            max_concurrency=4,
            use_threads=True,
        )

    def head(self, bucket: str, key: str) -> dict | None:
        from botocore.exceptions import ClientError

        try:
            return self.client.head_object(Bucket=bucket, Key=key)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise

    def put_new(self, bucket: str, key: str, body: bytes, content_type: str) -> None:
        """Create an object that must not exist yet (never overwrite)."""
        if self.head(bucket, key) is not None:
            raise RuntimeError(f"refusing to overwrite r2://{bucket}/{key}")
        self.client.put_object(
            Bucket=bucket,
            Key=key,
            Body=body,
            ContentType=content_type,
            Metadata={"sha256": hashlib.sha256(body).hexdigest()},
        )
        if self.head(bucket, key) is None:
            raise RuntimeError(f"write of r2://{bucket}/{key} could not be verified")

    def list_keys(self, bucket: str, prefix: str):
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for item in page.get("Contents", []):
                yield item["Key"]


def load_landing_state(r2: R2) -> dict[str, dict[str, set]]:
    """Per dataset code: version tokens with a receipt, and version tokens with data."""
    state: dict[str, dict[str, set]] = defaultdict(lambda: {"receipts": set(), "data": set()})
    for key in r2.list_keys(r2.landing, LANDING_PREFIX):
        code, _, name = key[len(LANDING_PREFIX) :].partition("/")
        parts = split_name(name)
        if not code or parts is None:
            continue
        token, _, ext = parts
        if ext == "receipt.json":
            state[code]["receipts"].add(token)
        elif ext == "tsv.gz":
            state[code]["data"].add(token)
    return state


def verify_landing(r2: R2, patterns: list[str]) -> dict:
    """Every receipt has its data file with the receipted size, in Landing or (once moved by
    landing.archive) in the Archive; data without receipt is listed."""
    from ingestion.common.r2 import archive_key, archived, read_receipt

    stored = archived(r2.client, r2.landing, "eurostat")
    receipts, sizes = [], {}
    paginator = r2.client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=r2.landing, Prefix=LANDING_PREFIX):
        for obj in page.get("Contents", []):
            code = obj["Key"][len(LANDING_PREFIX) :].partition("/")[0]
            if patterns and not any(fnmatch.fnmatch(code.lower(), p) for p in patterns):
                continue
            if obj["Key"].endswith(".receipt.json"):
                receipts.append(obj["Key"])
            else:
                sizes[obj["Key"]] = obj["Size"]

    def check(key: str) -> str:
        receipt = json.loads(read_receipt(r2.client, r2.landing, key))
        data_key = (receipt.get("object") or {}).get("key")
        if data_key not in sizes:
            held = stored.get(str(receipt.get("sha256")))
            if held and held["key"] == archive_key("eurostat", receipt["sha256"], data_key):
                return "archived"
            return "data_missing"
        if sizes[data_key] != receipt.get("size_bytes"):
            return "size_mismatch"
        return "ok"

    with ThreadPoolExecutor(max_workers=8) as pool:  # R2 throttles bursts of reads (as r2.landing_objects)
        outcomes = list(pool.map(check, receipts))
    receipted = {k[: -len(".receipt.json")] for k in receipts}
    orphans = sorted(k for k in sizes if k.rsplit(".", 2)[0] not in receipted and k[: -len(".tsv.gz")] not in receipted)
    tally = dict(Counter(outcomes))
    return {
        "receipts": len(receipts),
        "result": tally,
        "orphan_data_objects": len(orphans),
        "orphan_examples": orphans[:10],
        "problems": [
            {"receipt": k, "result": o} for k, o in zip(receipts, outcomes, strict=False) if o not in ("ok", "archived")
        ][:20],
    }
