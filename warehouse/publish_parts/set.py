"""One run is one set (PUBL-003): the files of the third form, under 06_published/v3/, and the list that names them.

A step that writes files of the third form stands in steps.yaml with "after: gold.publish", before the line of this
file, and writes them so:

    with set.part("kpi") as add:
        add("kpi/births.json", body)

A part that breaks off is noted, and then main() writes no list, so readers stay with the set before."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError
import jsonschema

from ingestion.common.r2 import s3

FOLDER = "06_published/v3/"
LIST = "06_published/v3/set.json"
HOURS = 24
VERSION = 3
TIME = "%Y-%m-%dT%H:%M:%SZ"
SCHEMA = Path(__file__).resolve().parents[1] / "published" / "schemas" / "v3" / "set.schema.json"

_run: dict[str, dict[str, Any]] = {}  # the files of this run, by their plain name
_state: dict[str, bool] = {"broke": False}  # True when a part of this run broke off


def now() -> datetime:
    """The time, in UTC. main() asks it here."""
    return datetime.now(UTC)


def name(file: str, body: bytes) -> str:
    """The name made from the content: the first 16 signs of its SHA-256 before the last ending. "kpi/births.json" ->
    "kpi/births.2c26b46b68ffc68f.json"."""
    stem, ending = file.rsplit(".", 1)
    return f"{stem}.{sha256(body).hexdigest()[:16]}.{ending}"


def _bucket() -> str:
    """The name of the bucket of the lakehouse."""
    return os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]


def _put(key: str, body: bytes) -> None:
    """Writes an object of the lakehouse bucket."""
    s3().put_object(Bucket=_bucket(), Key=key, Body=body)


def _get(key: str) -> bytes:
    """Reads an object of the lakehouse bucket."""
    return s3().get_object(Bucket=_bucket(), Key=key)["Body"].read()


def _drop(key: str) -> None:
    """Removes an object of the lakehouse bucket."""
    s3().delete_object(Bucket=_bucket(), Key=key)


def _listing() -> dict[str, datetime]:
    """Every object below FOLDER with the time it was last written."""
    found: dict[str, datetime] = {}
    token: dict[str, str] = {}
    while True:
        page = s3().list_objects_v2(Bucket=_bucket(), Prefix=FOLDER, **token)
        for item in page.get("Contents", []):
            found[item["Key"]] = item["LastModified"]
        if not page.get("IsTruncated"):
            return found
        token = {"ContinuationToken": page["NextContinuationToken"]}


@contextmanager
def part(title: str) -> Iterator[Callable[[str, bytes], str]]:
    """Gives add(file, body): writes the file as FOLDER + name(file, body) and answers that key."""

    def add(file: str, body: bytes) -> str:
        """Writes the file of this run and notes it for the list."""
        nm = name(file, body)
        _put(FOLDER + nm, body)
        _run[file] = {"file": file, "name": nm, "bytes": len(body), "sha256": sha256(body).hexdigest()}
        return FOLDER + nm

    finished = False
    try:
        yield add
        finished = True
    finally:
        if not finished:
            _state["broke"] = True


def current() -> dict[str, Any]:
    """The list that readers follow now: {"version": 3, "made": "YYYY-MM-DDTHH:MM:SSZ", "files": [{"file", "name",
    "bytes", "sha256"}], "left": [{"name", "since"}]}. left: names that a list before had and when they left it. Without
    a list both are empty."""
    try:
        body = _get(LIST)
    except ClientError as fault:
        if fault.response["Error"]["Code"] != "NoSuchKey":
            raise
        return {"version": VERSION, "made": "", "files": [], "left": []}
    return dict(json.loads(body))


def read(file: str) -> bytes | None:
    """The content of a file in the set that readers follow now, by its plain name ("changes.json"); None without."""
    for entry in current()["files"]:
        if entry["file"] == file:
            return _get(FOLDER + entry["name"])
    return None


def _leave(old: dict[str, Any], fresh: list[dict[str, Any]], stamp: str) -> list[dict[str, str]]:
    """The left list of the new set: names that came back are dropped, names that the old list had and this one lacks
    are added with the time of this run."""
    named = {entry["name"] for entry in fresh}
    kept = [item for item in old["left"] if item["name"] not in named]
    gone = [{"name": entry["name"], "since": stamp} for entry in old["files"] if entry["name"] not in named]
    return kept + gone


def _expired(made: datetime, since: str) -> bool:
    """Whether a name left the list more than HOURS before the time of this run."""
    return made - datetime.strptime(since, TIME).replace(tzinfo=UTC) > timedelta(hours=HOURS)


def _stale(made: datetime, listing: dict[str, datetime], keep: set[str]) -> list[str]:
    """The keys below FOLDER that no list names and that were written more than HOURS ago."""
    return [
        key
        for key, written in listing.items()
        if key != LIST and key.removeprefix(FOLDER) not in keep and made - written > timedelta(hours=HOURS)
    ]


def _check(new_list: dict[str, Any]) -> None:
    """Stops with the error of the schema when the list does not keep to it."""
    jsonschema.validate(new_list, json.loads(SCHEMA.read_text(encoding="utf-8")))


def main() -> int:
    """The last step: writes LIST with the files of this run, then removes files that no list has named for HOURS.
    Answers 1 and changes nothing when a part broke off."""
    broke = _state["broke"]
    fresh = list(_run.values())
    _run.clear()
    _state["broke"] = False
    if broke:
        return 1
    made = now()
    stamp = made.strftime(TIME)
    old = current()
    left = _leave(old, fresh, stamp)
    named = {entry["name"] for entry in fresh}
    keep = named | {item["name"] for item in left}
    expired = {item["name"] for item in left if _expired(made, item["since"])}
    doomed = [FOLDER + gone for gone in expired] + _stale(made, _listing(), keep)
    new_list = {
        "version": VERSION,
        "made": stamp,
        "files": fresh,
        "left": [item for item in left if item["name"] not in expired],
    }
    _check(new_list)
    _put(LIST, json.dumps(new_list, separators=(",", ":")).encode("utf-8"))
    for key in doomed:
        _drop(key)
    return 0
