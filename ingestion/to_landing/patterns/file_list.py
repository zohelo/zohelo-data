"""Finds the files of a page and those that are stored already, and stores a new one.

Moved here from ingestion/to_landing/patterns/bulk_file.py by FETCH-014.
Holds, unchanged: EXTENSIONS, CONTENT_TYPES, newest, prefix, landed, stamp, server_version, url_of, _Links,
links_matching, reduce_held, put_landed.
"""

from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import urljoin

from ingestion.common.r2 import get_with_backoff, remember_receipt
from ingestion.to_landing.patterns.file_check import reducer

EXTENSIONS = {"zip": "zip", "gzip": "gz", "7z": "7z", "json": "json", "pdf": "pdf", "raw": "bin"}

CONTENT_TYPES = {
    "zip": "application/zip",
    "gzip": "application/gzip",
    "7z": "application/x-7z-compressed",
    "json": "application/json",
    "pdf": "application/pdf",
    "raw": "application/octet-stream",
}


def newest(client: Any, bucket: str, source: str, entity: str) -> dict[str, Any]:
    """Receipt of the newest landed copy of an entity; raises when nothing has landed."""
    held = landed(client, bucket, prefix(source, entity))
    if not held:
        raise RuntimeError(f"{source}: no Landing receipts under {prefix(source, entity)}")
    return held[-1]


def prefix(source: str, entity: str, landing_root: str = "01_landing") -> str:
    """Landing folder of one entity."""
    return f"{landing_root}/{source}/snapshot/data/{entity}/"


def landed(client: Any, bucket: str, folder: str) -> list[dict[str, Any]]:
    """Receipts under a prefix, oldest landed first.

    Ordered by ``ingested_at``, not ``version_token``: the token mixes two time bases (the
    server's Last-Modified, or the download time when that header is missing), while a copy
    lands only when its bytes changed, so the last one landed is the current one.
    """
    keys = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=folder):
        keys += [o["Key"] for o in page.get("Contents", []) if o["Key"].endswith(".receipt.json")]
    rows = [{**json.loads(get_with_backoff(client, bucket, k)), "receipt_key": k} for k in keys]
    return sorted(rows, key=lambda r: r["ingested_at"])


def stamp(moment: datetime) -> str:
    """Layout timestamp YYYYMMDDTHHMMSSZ (UTC)."""
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def server_version(headers: dict[str, str]) -> str | None:
    """The response's Last-Modified as a layout timestamp, if any."""
    try:
        return stamp(parsedate_to_datetime(headers["Last-Modified"]))
    except (KeyError, TypeError, ValueError):
        return None


def url_of(spec: dict[str, Any]) -> str:
    """The file's URL; with ``url_date``, ``{date}`` is today's date (YYYYMMDD) in that time zone."""
    if not spec.get("url_date"):
        return spec["url"]
    from zoneinfo import ZoneInfo

    return spec["url"].format(date=datetime.now(ZoneInfo(spec["url_date"])).strftime("%Y%m%d"))


class _Links(HTMLParser):
    """Collects the href of every <a> tag, in page order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self.hrefs += [value for name, value in attrs if name == "href" and value]


def links_matching(html: str, page_url: str, pattern: str) -> list[str]:
    """Absolute URLs of the page's <a href> links that match ``pattern`` (re.search), in page order, without repeats."""
    parser = _Links()
    parser.feed(html)
    parser.close()
    found: list[str] = []
    for href in parser.hrefs:
        url = urljoin(page_url, href.strip())
        if re.search(pattern, url) and url not in found:
            found.append(url)
    return found


def reduce_held(client: Any, bucket: str, source: str, spec: dict[str, Any], landing_root: str) -> int:
    """Rewrite copies landed before ``reduce:`` was declared (still in Landing) to their allowed part, under the same
    key, and update their receipts; a copy already reduced is left alone. Returns the number rewritten."""
    done = 0
    for receipt in landed(client, bucket, prefix(source, spec["entity"], landing_root)):
        if receipt.get("detail", {}).get("reduced"):
            continue
        key = receipt["object"]["key"]
        try:
            held = client.get_object(Bucket=bucket, Key=key)
            body = held["Body"].read()
        except client.exceptions.NoSuchKey:
            continue  # moved to the Archive already; the Archive is handled by its retention
        reduced = reducer(spec["reduce"])(body)
        digest = sha256(reduced).hexdigest()
        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=reduced,
            ContentType=CONTENT_TYPES["raw"],
            Metadata={"sha256": digest},
            IfMatch=held["ETag"],
        )
        receipt_key = receipt.pop("receipt_key")
        receipt.update({"sha256": digest, "size_bytes": len(reduced), "original_sha256": receipt["sha256"]})
        receipt["detail"] = {
            **receipt.get("detail", {}),
            "reduced": spec["reduce"],
            "reduced_at": stamp(datetime.now(UTC)),
        }
        rewritten = json.dumps(receipt, indent=2, sort_keys=True).encode()
        etag = client.head_object(Bucket=bucket, Key=receipt_key)["ETag"]
        client.put_object(Bucket=bucket, Key=receipt_key, ContentType="application/json", Body=rewritten, IfMatch=etag)
        remember_receipt(bucket, receipt_key, rewritten)  # the receipt cache must not serve the replaced bytes
        done += 1
    return done


def put_landed(
    client: Any,
    bucket: str,
    source: str,
    spec: dict[str, Any],
    path: Path,
    held: list[dict[str, Any]],
    file: dict[str, Any],
    origin: dict[str, Any],
    detail: dict[str, Any],
    landing_root: str,
) -> str:
    """Upload a checked local file as the entity's new Landing copy, verify it, write its core receipt (schema 3);
    returns the object key. ``file``: sha256, size_bytes, version_token, ingested_at; ``origin``: version_basis,
    source_url, final_url; ``detail``: the pattern's own section (its first key names the pattern)."""
    fmt = spec.get("format", "raw")
    folder = prefix(source, spec["entity"], landing_root)
    key = f"{folder}{file['version_token']}__{file['ingested_at']}.{EXTENSIONS[fmt]}"
    client.upload_file(
        str(path), bucket, key, ExtraArgs={"ContentType": CONTENT_TYPES[fmt], "Metadata": {"sha256": file["sha256"]}}
    )
    head = client.head_object(Bucket=bucket, Key=key)
    if head["ContentLength"] != file["size_bytes"] or (head.get("Metadata") or {}).get("sha256") != file["sha256"]:
        raise RuntimeError(f"Landing write could not be verified: {key}")
    receipt = {
        "schema_version": 3,
        "kind": f"{source}_landing",
        "source_id": source,
        "entity": spec["entity"],
        "content": "snapshot",
        "area": "data",
        "version_token": file["version_token"],
        "version_basis": origin["version_basis"],
        "ingested_at": file["ingested_at"],
        "source_url": origin["source_url"],
        "final_url": origin["final_url"],
        "sha256": file["sha256"],
        "size_bytes": file["size_bytes"],
        "object": {"bucket": bucket, "key": key},
        "replaces_sha256": held[-1]["sha256"] if held else None,
        "code_sha": os.environ.get("GITHUB_SHA", ""),
        "detail": {"format": fmt, **detail},
    }
    client.put_object(
        Bucket=bucket,
        Key=key.rsplit(".", 1)[0] + ".receipt.json",
        ContentType="application/json",
        Body=json.dumps(receipt, indent=2, sort_keys=True).encode(),
    )
    return key
