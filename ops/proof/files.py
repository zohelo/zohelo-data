"""A temporary object store inside the program of the check: files only, no tables, ready in a second.

    from ops.proof.files import Files

    with Files() as files:
        files.land("nbp_interest_rates", "rates_archive", b"<xml .../>")
        run_the_source()
        files.keys("01_landing/")

It holds the same two buckets as the large store and has its `land` and `files`. Programs started beside the check do
not see it. Inside a block with a Publisher, open this one first.
"""

from __future__ import annotations

import json
import os
from typing import Any

import ops.proof.store as large

os.environ.setdefault("MOTO_S3_CUSTOM_ENDPOINTS", large.SETTINGS["STORAGE_ENDPOINT_URL"])


class Files(large.Store):
    """An empty object store for as long as the block runs."""

    def __init__(self) -> None:
        super().__init__()
        self._stand_in: Any = None

    def __enter__(self) -> Files:
        from moto import mock_aws

        from ingestion.common import r2

        self._before = dict(os.environ)
        kept = {**large.environment(), "MOTO_S3_CUSTOM_ENDPOINTS": large.SETTINGS["STORAGE_ENDPOINT_URL"]}
        os.environ.clear()
        os.environ.update(kept)
        self._stand_in = mock_aws()
        self._stand_in.start()
        r2._receipts.clear()
        for bucket in large.BUCKETS:
            self.files.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "auto"})
        return self

    def __exit__(self, *_: object) -> None:
        self._stand_in.stop()
        os.environ.clear()
        os.environ.update(self._before)

    def keys(self, start: str = "", bucket: str = large.BUCKETS[0]) -> list[str]:
        """The names of all files that begin like this, sorted."""
        pages = self.files.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=start)
        return sorted(item["Key"] for page in pages for item in page.get("Contents", []))

    def read(self, key: str, bucket: str = large.BUCKETS[0]) -> bytes:
        """The bytes of one file."""
        return bytes(self.files.get_object(Bucket=bucket, Key=key)["Body"].read())

    def put(self, key: str, body: bytes, bucket: str = large.BUCKETS[0], **more: Any) -> None:  # type: ignore[override]
        """Writes one file as it is."""
        self.files.put_object(Bucket=bucket, Key=key, Body=body, **more)

    def receipts(self, source: str) -> list[dict[str, Any]]:
        """The receipts of a source, in the order of their names."""
        found = [key for key in self.keys(f"01_landing/{source}/") if key.endswith(".receipt.json")]
        return [json.loads(self.read(key)) for key in found]
