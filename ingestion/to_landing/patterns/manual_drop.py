"""Manual drops: bulk_file entities whose files the owner downloads in a browser and uploads to R2 (D43).

For a host that refuses the runners (bot protection, TLS, robots.txt; O44 forbids going around it), the owner
downloads the files and uploads them to the private Landing bucket under a dated drop folder::

    01_landing/<source_system>/manual/<YYYY-MM-DD>/<file name as downloaded>

A file of the source YAML declares ``manual: <file-name pattern>`` instead of ``url`` / ``url_from``
(fnmatch on the name, e.g. ``"stopy_*.xlsx"``); ``format`` and ``reduce`` work as for any bulk_file file.
Landing never contacts the host. ``landing: extract`` reads every drop of the entity not landed yet, oldest
folder first, checks its format and lands it in the normal layout with a core receipt (version = the folder's
date, ``source_url`` = the drop object), only when its bytes differ from the newest copy; Bronze reads it like
any Landing file. A drop older than the newest landed version is an error and stays where it is, unless its
bytes match a landed copy (then it is redundant: deleted once that copy is archived, skipped until then).

A drop file is deleted only when the Archive holds its bytes (verified by ``landing.archive``): the receipt
that landed it names it (``detail.drop``: key, ETag, size, SHA-256), or the drop is byte-identical to a copy
that is archived. Until then it stays and is skipped. Files in ``manual/`` that no declared file matches, or
that are not in a ``YYYY-MM-DD`` folder, are reported and left alone.
"""

from __future__ import annotations

from datetime import UTC, datetime
from fnmatch import fnmatch
from hashlib import sha256
from pathlib import Path
import re
import tempfile
from typing import Any

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def root(source: str, landing_root: str = "01_landing") -> str:
    """The source's drop folder."""
    from ingestion.common.r2 import MANUAL

    return f"{landing_root}/{source}/{MANUAL}"


def listing(client: Any, bucket: str, source: str, landing_root: str = "01_landing") -> dict[str, list[dict]]:
    """The objects under the drop folder: ``drops`` (in a valid dated folder; date, name, key, etag, size),
    oldest folder first, and ``stray`` keys (any other place, or a folder that is not a real date)."""
    base = root(source, landing_root)
    drops, stray = [], []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=base):
        for item in page.get("Contents", []):
            rest = item["Key"][len(base) :].lstrip("/")
            folder, _, name = rest.partition("/")
            if not name or "/" in name or not DATE.fullmatch(folder) or not _real_date(folder):
                if rest and not rest.endswith("/"):  # a folder marker of the dashboard is not a file
                    stray.append(item["Key"])
                continue
            drops.append(
                {
                    "date": folder,
                    "name": name,
                    "key": item["Key"],
                    "etag": str(item.get("ETag", "")).strip('"'),
                    "size": int(item["Size"]),
                }
            )
    return {"drops": sorted(drops, key=lambda d: (d["date"], d["name"])), "stray": stray}


def _real_date(text: str) -> bool:
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def matching(drops: list[dict], spec: dict[str, Any]) -> list[dict]:
    """The drops of one declared file, oldest first; two matches in one folder are an error (which one is it?)."""
    found = [d for d in drops if fnmatch(d["name"], spec["manual"])]
    dates = [d["date"] for d in found]
    twice = sorted({d for d in dates if dates.count(d) > 1})
    if twice:
        raise RuntimeError(f"{spec['entity']}: manual {spec['manual']!r} matches more than one file in {twice}")
    return found


def version(date: str) -> str:
    """The layout version of a drop folder's date (midnight UTC)."""
    return date.replace("-", "") + "T000000Z"


def recorded(drop: dict, receipts: list[dict]) -> dict | None:
    """The receipt that landed this drop object (same key, ETag and size), if any."""
    for receipt in receipts:
        named = (receipt.get("detail") or {}).get("drop") or {}
        if (named.get("key"), named.get("etag"), named.get("size")) == (drop["key"], drop["etag"], drop["size"]):
            return receipt
    return None


def clear(client: Any, bucket: str, drops: list[dict], receipts: list[dict], stored: dict[str, Any]) -> list[str]:
    """Delete the drops whose landed copy the Archive holds (``stored``: Archive objects by SHA-256); returns
    the deleted keys. A drop no receipt names is never deleted here."""
    deleted = []
    for drop in drops:
        receipt = recorded(drop, receipts)
        if receipt and receipt["sha256"] in stored:
            client.delete_object(Bucket=bucket, Key=drop["key"])
            deleted.append(drop["key"])
    return deleted


def fetch(client: Any, bucket: str, key: str, path: Path) -> tuple[str, int]:
    """Copy a drop object to a local file; returns (sha256, size)."""
    digest, size = sha256(), 0
    body = client.get_object(Bucket=bucket, Key=key)["Body"]
    with path.open("wb") as handle:
        for block in iter(lambda: body.read(8 << 20), b""):
            handle.write(block)
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def load(
    client: Any,
    bucket: str,
    source: str,
    spec: dict[str, Any],
    drops: list[dict],
    stored: dict[str, Any],
    landing_root: str,
) -> list[dict[str, Any]]:
    """Land every drop of one declared file not landed yet (oldest first); clear the archived ones."""
    from ingestion.to_landing.patterns import bulk_file

    fmt = spec.get("format", "raw")
    folder = bulk_file.prefix(source, spec["entity"], landing_root)
    mine = matching(drops, spec)
    held = bulk_file.landed(client, bucket, folder)
    results: list[dict[str, Any]] = []
    deleted = clear(client, bucket, mine, held, stored)
    if deleted:
        results.append({"entity": spec["entity"], "outcome": "drops cleared (archived)", "keys": deleted})
    for drop in (d for d in mine if d["key"] not in deleted):
        row: dict[str, Any] = {"entity": spec["entity"], "drop": drop["key"]}
        if recorded(drop, held):
            results.append({**row, "outcome": "landed, waiting for the Archive"})
            continue
        older = bool(held) and version(drop["date"]) < held[-1]["version_token"]
        with tempfile.TemporaryDirectory(prefix=f"zohelo-{source}-") as temporary:
            path = Path(temporary) / f"file.{bulk_file.EXTENSIONS[fmt]}"
            raw_digest, raw_size = fetch(client, bucket, drop["key"], path)
            if raw_size != drop["size"]:
                raise RuntimeError(f"{drop['key']}: read {raw_size} of {drop['size']} bytes")
            detail = bulk_file.check_format(path, fmt)
            digest, size = raw_digest, raw_size
            if spec.get("reduce"):
                digest, size = bulk_file.reduce_file(path, spec["reduce"])
                detail = {**detail, "reduced": spec["reduce"]}
            # A drop older than the newest landed version is redundant when its bytes match any landed copy
            # (e.g. an unchanged drop kept until the Archive held it, then a changed newer drop landed); a
            # newer drop is redundant only when it matches the newest copy (a return to older bytes is a change).
            same = any(r["sha256"] == digest for r in held) if older else bool(held) and held[-1]["sha256"] == digest
            if older and not same:
                raise RuntimeError(
                    f"{drop['key']}: older than the newest landed version {held[-1]['version_token']} and not a "
                    "copy of a landed file; move it out of manual/ or into a newer dated folder"
                )
            if same:
                if digest in stored:  # identical bytes are archived already: the drop is redundant
                    client.delete_object(Bucket=bucket, Key=drop["key"])
                    results.append({**row, "outcome": "unchanged, drop cleared (archived)"})
                else:
                    results.append({**row, "outcome": "unchanged, drop kept until the Archive holds the copy"})
                continue
            ingested = bulk_file.stamp(datetime.now(UTC))
            named = {"key": drop["key"], "etag": drop["etag"], "size": drop["size"], "sha256": raw_digest}
            key = bulk_file.put_landed(
                client,
                bucket,
                source,
                spec,
                path,
                held,
                {"sha256": digest, "size_bytes": size, "version_token": version(drop["date"]), "ingested_at": ingested},
                {"version_basis": "manual drop date", "source_url": f"r2://{bucket}/{drop['key']}", "final_url": None},
                {"pattern": "manual_drop", **detail, "drop": named},
                landing_root,
            )
        held = bulk_file.landed(client, bucket, folder)
        results.append(
            {
                **row,
                "outcome": "landed_changed" if len(held) > 1 else "landed_new",
                "key": key,
                "sha256": digest,
                "size_mb": round(size / 1e6, 1),
                "version": version(drop["date"]),
            }
        )
    if not mine:
        results.append({"entity": spec["entity"], "outcome": "no drop"})
    return results


def inspect(client: Any, bucket: str, source: str, spec: dict[str, Any], drops: list[dict], landing_root: str) -> dict:
    """The entity's state without reading any file: drops waiting, newest drop, newest landed version."""
    from ingestion.to_landing.patterns import bulk_file

    held = bulk_file.landed(client, bucket, bulk_file.prefix(source, spec["entity"], landing_root))
    mine = matching(drops, spec)
    waiting = [d["key"] for d in mine if not recorded(d, held)]
    state = "stale" if waiting else ("current" if held else "missing")
    return {
        "manual": spec["manual"],
        "drops_waiting": waiting[:10],
        "newest_drop": mine[-1]["date"] if mine else None,
        "state": state,
    }


def unmatched(drops: list[dict], specs: list[dict[str, Any]]) -> list[str]:
    """Drop keys that no declared manual file matches."""
    patterns = [s["manual"] for s in specs if s.get("manual")]
    return [d["key"] for d in drops if not any(fnmatch(d["name"], p) for p in patterns)]
