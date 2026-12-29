"""The second copy of the original files in Google Drive (STORE-008): `python -m ops.cost.second_copy copy`.

What lies in the folder of the second copy:

    pack-20270102T071000Z-1.tar         a tar file without compression, the first of the run that began at this time
    pack-20270102T071000Z-1.tar.json    its index: a JSON list with one entry for each file or receipt in it
    file-<sha256>                       one stored file of more than PACK bytes, as it is
    file-<sha256>.json                  its index, with one entry

An entry: {"key", "source", "sha256" (null for a receipt), "zst" (true or false), "start", "size"}. key is the place in
01_landing, also for a file that is read from the Archive. start and size are the place of the stored bytes in the pack:
pack[start : start + size]. The names in the tar file are the keys."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import partial
from hashlib import sha256
import io
import json
import os
import tarfile
import tempfile
from typing import Any

from botocore.exceptions import ClientError
import zstandard

from ingestion.common.r2_parts.files import (
    RECEIPT_SUFFIX,
    archived,
    get_with_backoff,
    landing_objects,
    raw_chunks,
    storage_client,
)
from ops.alerts.cause import close_alert, raise_alert
from ops.cost.drive import Drive, KeyRefused

PACK = 1000**3  # bytes of a pack at most, with everything that belongs to the tar file
COPY_LIMIT = 400 * 1000**3  # bytes of all files in the folder at most
KEEP_FREE = 500 * 1000**3  # bytes of the plan that stay free for the owner
HOURS = 5
WORKERS = 16
STATE = "_control/state/second_copy.json"  # in the storage STORAGE_LAKEHOUSE_BUCKET_NAME
LANDING = "01_landing/"
ARCHIVE = "05_archive/"
TAR_OVERHEAD = 4096  # bytes of the header and the padding of one member, at most
PIECE = 8 << 20  # bytes of one part of a file sent to Google
CAUSES = ("second-copy:content", "second-copy:full", "second-copy:key")
ALERT_TEXT: dict[str, tuple[str, str, str, str]] = {  # cause: what, the start of what is affected, to do, who
    "second-copy:content": (
        "A file differs from its receipt",
        "These files are left out, as they differ from their receipts:",
        "check each file in 01_landing or in the Archive against its receipt; the other files are copied",
        "maintainer",
    ),
    "second-copy:full": (
        "The second copy is full",
        "The second copy stops before its next pack:",
        "make room in the plan of the owner, or lower what the second copy keeps",
        "the owner",
    ),
    "second-copy:key": (
        "The second copy cannot ask Google",
        "The second copy does not run:",
        "give the second copy its keys again",
        "the owner",
    ),
}


def now() -> datetime:
    """The time, in UTC."""
    return datetime.now(UTC)


def main(arguments: list[str] | None = None) -> int:
    """Sends what is missing: source by source, in each its files by SHA-256 and then its receipts by key. 0, also when
    a limit or a missing right stopped it, because then the owner has an alert.

    STATE afterwards: {"start", "end" ("YYYY-MM-DDTHH:MMZ"), "files", "receipts" (entries in all indexes now), "bytes"
    (of all files of the folder), "missing" (files and receipts that no index names yet), "unknown" (a list of texts:
    the fault of each source for which landing_objects raised RuntimeError; the other sources are copied), "test" (as it
    was; left out when there was none)}."""
    parser = argparse.ArgumentParser(description="Sends what the second copy of the original files lacks.")
    parser.add_argument("command", choices=["copy"])
    parser.parse_args(arguments)
    return copy_missing()


def copy_missing() -> int:
    """Sends the files and receipts that the second copy lacks, then writes the state of the run; 0."""
    start = now()
    landing = os.environ["STORAGE_LANDING_BUCKET_NAME"]
    lake = os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]
    client = storage_client()
    faults: dict[str, list[str]] = {}
    try:
        drive = Drive(
            os.environ.get("SECOND_COPY_CLIENT_ID", ""),
            os.environ.get("SECOND_COPY_CLIENT_SECRET", ""),
            os.environ.get("SECOND_COPY_REFRESH_TOKEN", ""),
        )
        entries = _entries(drive)
        unknown, items = _all_items(client, landing, lake)
        entries += _send_all(drive, client, start, _missing(items, entries), faults)
        _write_state(client, lake, _state(drive, start, entries, items, unknown))
    except KeyRefused as fault:
        _raise("second-copy:key", [str(fault)], start)
        return 0
    _close(faults, start)
    return 0


def _stamp(moment: datetime) -> str:
    """The time as the names of the packs have it, for example 20270102T071000Z."""
    return moment.strftime("%Y%m%dT%H%M%SZ")


def _minute(moment: datetime) -> str:
    """The time as the state has it, for example 2027-01-02T07:10Z."""
    return moment.strftime("%Y-%m-%dT%H:%MZ")


def _ident(entry: dict[str, Any]) -> str:
    """What makes an entry the same as another: its SHA-256, or its key for a receipt."""
    return entry["sha256"] or entry["key"]


def _item(source: str, sha: str | None, key: str, stored: str, size: int) -> dict[str, Any]:
    """One file or receipt to send: its key in 01_landing, its SHA-256 (None for a receipt) and where its bytes lie."""
    return {"source": source, "sha256": sha, "key": key, "stored": stored, "size": size}


def _sources(client: Any, landing: str) -> list[str]:
    """The sources: the folders below 01_landing/."""
    found: list[str] = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=landing, Prefix=LANDING, Delimiter="/"):
        found += [item["Prefix"][len(LANDING) : -1] for item in page.get("CommonPrefixes", [])]
    return found


def _listing(client: Any, bucket: str, prefix: str) -> dict[str, int]:
    """The keys that begin with the prefix, with their sizes in bytes."""
    found: dict[str, int] = {}
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            found[item["Key"]] = item["Size"]
    return found


def _file_item(source: str, digest: str, key: str, placed: dict[str, int], archive: dict[str, Any]) -> dict[str, Any]:
    """The item of one file: read from 01_landing when it lies there, else from its copy in the Archive."""
    if key in placed:
        return _item(source, digest, key, key, placed[key])
    copy = archive[digest]
    return _item(source, digest, key, copy["key"], copy["size"])


def _source_items(client: Any, landing: str, lake: str, source: str) -> list[dict[str, Any]]:
    """The items of one source: its files by SHA-256 and its receipts by key. RuntimeError when landing_objects
    fails."""
    placed = _listing(client, landing, f"{LANDING}{source}/")
    archive = archived(client, lake, source)
    found = [
        _file_item(source, digest, entry["key"], placed, archive)
        for digest, entry in landing_objects(client, landing, source).items()
    ]
    return found + [_item(source, None, key, key, size) for key, size in placed.items() if key.endswith(RECEIPT_SUFFIX)]


def _all_items(client: Any, landing: str, lake: str) -> tuple[list[str], list[dict[str, Any]]]:
    """The items of every source that can be read, and the fault of each source that cannot."""
    unknown: list[str] = []
    items: list[dict[str, Any]] = []
    for source in _sources(client, landing):
        try:
            items += _source_items(client, landing, lake, source)
        except RuntimeError as fault:
            unknown.append(f"{LANDING}{source}/: {fault}")
    return unknown, items


def _entries(drive: Drive) -> list[dict[str, Any]]:
    """The entries of every index in the folder of the second copy."""
    found: list[dict[str, Any]] = []
    for item in drive.files():
        if item["name"].endswith(".json"):
            found += json.loads(drive.read(item["id"], 0, item["size"]))
    return found


def _missing(items: list[dict[str, Any]], entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The items that no index names yet, each once, in the order of source and SHA-256, receipts after the files."""
    known = {_ident(entry) for entry in entries}
    found: list[dict[str, Any]] = []
    for item in items:
        if _ident(item) not in known:
            known.add(_ident(item))
            found.append(item)
    return sorted(found, key=lambda item: (item["source"], item["sha256"] is None, _ident(item)))


def _batches(items: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The items cut into packs, each of at most PACK bytes with the tar header of every item."""
    batches: list[list[dict[str, Any]]] = []
    used = 0
    for item in items:
        cost = _cost(item)
        if not batches or used + cost > PACK:
            batches.append([])
            used = 0
        batches[-1].append(item)
        used += cost
    return batches


def _cost(item: dict[str, Any]) -> int:
    """The bytes that an item takes in a pack: its size, its tar header and its name."""
    return item["size"] + TAR_OVERHEAD + len(item["key"])


def _alone(item: dict[str, Any]) -> bool:
    """True for a file too large for a pack: it is sent as it is, under its own name."""
    return item["sha256"] is not None and _cost(item) > PACK


def _entry(item: dict[str, Any], start: int, size: int) -> dict[str, Any]:
    """The index entry of an item, with the place of its bytes: in the pack, or 0 for a file sent as it is."""
    return {
        "key": item["key"],
        "source": item["source"],
        "sha256": item["sha256"],
        "zst": item["stored"].endswith(".zst"),
        "start": start,
        "size": size,
    }


def _location(item: dict[str, Any]) -> tuple[str, str]:
    """The bucket and the key where the bytes of an item are stored: its Archive copy, else its file in 01_landing."""
    if item["stored"].startswith(ARCHIVE):
        return os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"], item["stored"]
    return os.environ["STORAGE_LANDING_BUCKET_NAME"], item["stored"]


def _stored(client: Any, item: dict[str, Any]) -> bytes:
    """The bytes as they are stored, read whole."""
    return get_with_backoff(client, *_location(item))


def _digest(client: Any, item: dict[str, Any]) -> str:
    """The SHA-256 of the original bytes of an item, read in pieces (unpacked when the copy ends with .zst)."""
    digest = sha256()
    bucket, key = _location(item)
    for block in raw_chunks(client, bucket, key):
        digest.update(block)
    return digest.hexdigest()


def _stored_chunks(client: Any, item: dict[str, Any]) -> Iterator[bytes]:
    """The bytes as they are stored, in pieces of PIECE bytes."""
    bucket, key = _location(item)
    body = client.get_object(Bucket=bucket, Key=key)["Body"]
    try:
        yield from iter(partial(body.read, PIECE), b"")
    finally:
        body.close()


def _send_file(drive: Drive, client: Any, item: dict[str, Any], faults: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Sends a stored file of more than a pack as file-<sha256>, with its index, once its SHA-256 is right; the
    entry."""
    if _digest(client, item) != item["sha256"]:
        _wrong(faults, item["key"])
        return []
    name = f"file-{item['sha256']}"
    drive.put(name, _stored_chunks(client, item), item["size"])
    entry = _entry(item, 0, item["size"])
    index = json.dumps([entry], separators=(",", ":")).encode("utf-8")
    drive.put(f"{name}.json", [index], len(index))
    return [entry]


def _wrong(faults: dict[str, list[str]], key: str) -> None:
    """Notes a file whose content differs from its receipt, for the alert of the content."""
    faults.setdefault("second-copy:content", []).append(key)


def _original_digest(body: bytes, stored: str) -> str:
    """The SHA-256 of the original bytes of a stored body: unpacked first when the stored copy ends with .zst."""
    original = zstandard.ZstdDecompressor().decompressobj().decompress(body) if stored.endswith(".zst") else body
    return sha256(original).hexdigest()


def _verified(
    batch: list[dict[str, Any]], contents: list[bytes], faults: dict[str, list[str]]
) -> list[tuple[dict[str, Any], bytes]]:
    """The items whose original bytes have the SHA-256 of their receipt, with their stored bytes; the others are
    noted."""
    kept: list[tuple[dict[str, Any], bytes]] = []
    for item, body in zip(batch, contents, strict=True):
        if item["sha256"] is None or _original_digest(body, item["stored"]) == item["sha256"]:
            kept.append((item, body))
        else:
            _wrong(faults, item["key"])
    return kept


def _folder_bytes(drive: Drive) -> int:
    """The bytes that the files of the copy hold, indexes included."""
    return sum(item["size"] for item in drive.files())


def _packs(start: datetime, missing: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    """The packs of the missing items that are not sent as they are, each with its name."""
    packed = [item for item in missing if not _alone(item)]
    return [(f"pack-{_stamp(start)}-{number}.tar", batch) for number, batch in enumerate(_batches(packed), start=1)]


def _may_send(drive: Drive, start: datetime, cost: int, used: int, faults: dict[str, list[str]]) -> bool:
    """False when the run ends before this part: after HOURS, or when a limit would be passed."""
    if now() - start >= timedelta(hours=HOURS):
        return False
    free = drive.free()
    if used + cost <= COPY_LIMIT and (free is None or free - cost >= KEEP_FREE):
        return True
    faults.setdefault("second-copy:full", []).append(f"the copy holds {used} bytes, the next part {cost} bytes")
    return False


def _raise(cause: str, names: list[str], start: datetime) -> None:
    """Opens the alert of the cause, or adds the day to it, with the names it is about."""
    what, affected, to_do, who = ALERT_TEXT[cause]
    raise_alert(cause, what, start.date().isoformat(), f"{affected} {'; '.join(names)}.", to_do, who)


def _close(faults: dict[str, list[str]], start: datetime) -> None:
    """Raises the alert of each cause met in this run and closes the alert of each cause that was not."""
    for cause in CAUSES:
        if cause in faults:
            _raise(cause, faults[cause], start)
        else:
            close_alert(cause)


def _send_all(
    drive: Drive, client: Any, start: datetime, missing: list[dict[str, Any]], faults: dict[str, list[str]]
) -> list[dict[str, Any]]:
    """Sends the missing items, each file of more than a pack as it is and the rest in packs, while the limits allow;
    the entries of what was sent."""
    plans: list[tuple[int, Callable[[], list[dict[str, Any]]]]] = [
        (item["size"], partial(_send_file, drive, client, item, faults)) for item in missing if _alone(item)
    ]
    plans += [
        (sum(_cost(item) for item in batch), partial(_send_pack, drive, client, batch, name, faults))
        for name, batch in _packs(start, missing)
    ]
    sent: list[dict[str, Any]] = []
    used = _folder_bytes(drive)
    for cost, send in plans:
        if not _may_send(drive, start, cost, used, faults):
            break
        sent += send()
        used += cost
    return sent


def _fetch(client: Any, batch: list[dict[str, Any]]) -> list[bytes]:
    """The stored bytes of the items, read by WORKERS at a time, in the order of the items."""
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        return list(pool.map(partial(_stored, client), batch))


def _write_tar(path: str, batch: list[dict[str, Any]], contents: list[bytes]) -> None:
    """Writes the tar file without compression: one member for each item, named by its key."""
    with tarfile.open(path, "w:") as tar:
        for item, body in zip(batch, contents, strict=True):
            info = tarfile.TarInfo(item["key"])
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))


def _placed(path: str, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The entries of the pack: each item with the place of its bytes in the tar file."""
    with tarfile.open(path, "r:") as tar:
        members = {member.name: member for member in tar.getmembers()}
    return [_entry(item, members[item["key"]].offset_data, members[item["key"]].size) for item in batch]


def _chunks(path: str) -> Iterator[bytes]:
    """The file in pieces of PIECE bytes, one after the other."""
    with open(path, "rb") as file:
        yield from iter(partial(file.read, PIECE), b"")


def _send_pack(
    drive: Drive, client: Any, batch: list[dict[str, Any]], name: str, faults: dict[str, list[str]]
) -> list[dict[str, Any]]:
    """Makes the pack of the items whose content is right in the temporary folder, sends it and then its index; the
    entries of the index, none when no item is left."""
    kept = _verified(batch, _fetch(client, batch), faults)
    if not kept:
        return []
    items = [item for item, _ in kept]
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, name)
        _write_tar(path, items, [body for _, body in kept])
        entries = _placed(path, items)
        index = json.dumps(entries, separators=(",", ":")).encode("utf-8")
        drive.put(name, _chunks(path), os.path.getsize(path))
        drive.put(f"{name}.json", [index], len(index))
    return entries


def _state(
    drive: Drive, start: datetime, entries: list[dict[str, Any]], items: list[dict[str, Any]], unknown: list[str]
) -> dict[str, Any]:
    """What the run leaves for the owner: the counts, the bytes, the sources that could not be read and the times."""
    known = {_ident(entry) for entry in entries}
    return {
        "start": _minute(start),
        "end": _minute(now()),
        "files": sum(entry["sha256"] is not None for entry in entries),
        "receipts": sum(entry["sha256"] is None for entry in entries),
        "bytes": sum(item["size"] for item in drive.files()),
        "missing": sum(_ident(item) not in known for item in items),
        "unknown": unknown,
    }


def _read_state(client: Any, lake: str) -> dict[str, Any]:
    """The state of the last run; {} when no run has written one yet."""
    try:
        return json.loads(client.get_object(Bucket=lake, Key=STATE)["Body"].read())
    except ClientError as fault:
        if fault.response["Error"]["Code"] != "NoSuchKey":
            raise
        return {}


def _write_state(client: Any, lake: str, state: dict[str, Any]) -> None:
    """Writes the state of the run; the test field of the last state stays as it was."""
    previous = _read_state(client, lake)
    if "test" in previous:
        state["test"] = previous["test"]
    client.put_object(Bucket=lake, Key=STATE, Body=json.dumps(state, separators=(",", ":")).encode("utf-8"))


if __name__ == "__main__":
    raise SystemExit(main())
