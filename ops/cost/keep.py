"""How long each layer is kept, and what a rule would free of the original files (STORE-006)."""

from __future__ import annotations

from typing import Any

from ingestion.common.r2 import archived, landing_objects, req, s3
from ingestion.common.retention import known_versions, latest_digests, old_receipts


def frees(source: str, keep_last: int) -> dict[str, Any]:
    """What "keep the last <n>" would free of the original files of a source: {"versions": 28, "gb": 1.4}."""
    client, bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME")
    meta = landing_objects(client, bucket, source)
    stored = archived(client, bucket, source)
    versions = known_versions(meta, old_receipts(client, bucket, source))
    kept = latest_digests(versions, keep_last)
    seen = {digest for rows in versions.values() for _version, _ingested, digest in rows}
    doomed = [obj for digest, obj in stored.items() if digest in seen and digest not in kept]
    return {"versions": len(doomed), "gb": round(sum(obj["size"] for obj in doomed) / 1e9, 1)}


def main() -> int:
    """The step storage.keep, weekly; the report of the sources is added by a later part."""
    return 0
