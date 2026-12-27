"""A pretend file storage in memory, for proofs that need files of a certain age or size, or the lock of the storage.

    with bucket() as files:                                      a client of boto3 made in the block gets these files
        files.put("landing", "05_archive/x/raw/a.bin", b"...", days=40, size=50_000_000)
        files.lock("landing", "05_archive/", days=90)            as the lock of Cloudflare R2: no deleting, no replacing
        main()
        files.keys("landing"), files.body("landing", key), files.asked("get_object")

A file has the size that is named, or else the length of its content. The two storages have the names "landing" and
"lake", and the settings of the storage are those of ops/proof/store.py. A program sees the answers of the real service:
a missing file is an error with the code NoSuchKey (404), a locked one ObjectLockedByBucketPolicy (409); when several
files are deleted together, the locked ones stand under "Errors" of the answer and the others are gone.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import md5
import io
from tempfile import gettempdir
from typing import Any
from unittest import mock

from botocore.exceptions import ClientError
from botocore.response import StreamingBody

from ops.proof.store import SETTINGS

LOCKED = "ObjectLockedByBucketPolicy"


def _error(code: str, status: int, operation: str) -> ClientError:
    answer: Any = {"Error": {"Code": code, "Message": code}, "ResponseMetadata": {"HTTPStatusCode": status}}
    return ClientError(answer, operation)


class Bucket:
    """The files, and the client that a program uses."""

    def __init__(self) -> None:
        self._files: dict[tuple[str, str], dict[str, Any]] = {}
        self._locks: list[tuple[str, str, timedelta]] = []
        self._asked: list[tuple[str, str]] = []
        self.clock = lambda: datetime.now(UTC)  # a proof may put another time
        self.meta = mock.MagicMock()  # the client's own settings, which programs only add to
        self.exceptions = mock.Mock(ClientError=ClientError, NoSuchKey=ClientError)

    def put(
        self, place: str, key: str, body: bytes = b"x", *, days: float = 0, size: int | None = None, **more: Any
    ) -> None:
        """Puts a file that is so many days old."""
        self._files[place, key] = {
            "Body": body,
            "Size": len(body) if size is None else size,
            "LastModified": self.clock() - timedelta(days=days),
            "ETag": f'"{md5(body, usedforsecurity=False).hexdigest()}"',
            **more,
        }

    def lock(self, place: str, prefix: str, days: float) -> None:
        """No file below prefix can be deleted or replaced before it has this age."""
        self._locks.append((place, prefix, timedelta(days=days)))

    def keys(self, place: str, prefix: str = "") -> list[str]:
        """The names of the files."""
        return sorted(key for where, key in self._files if where == place and key.startswith(prefix))

    def body(self, place: str, key: str) -> bytes:
        """The content of a file."""
        return bytes(self._files[place, key]["Body"])

    def asked(self, operation: str, part: str = "") -> int:
        """How often a program asked for this ("get_object") with a name that holds the part."""
        return sum(1 for name, key in self._asked if name == operation and part in key)

    def _locked(self, place: str, key: str) -> bool:
        held = self._files.get((place, key))
        age = self.clock() - held["LastModified"] if held else None
        return age is not None and any(
            place == where and key.startswith(prefix) and age < days for where, prefix, days in self._locks
        )

    def _find(self, operation: str, place: str, key: str) -> dict[str, Any]:
        self._asked.append((operation, key))
        if (place, key) not in self._files:
            raise _error("NoSuchKey" if operation == "get_object" else "404", 404, operation)
        return self._files[place, key]

    # ------------------------------------------------------------------ the client, by the names of boto3

    def list_objects_v2(self, Bucket: str, Prefix: str = "", **_: Any) -> dict[str, Any]:
        self._asked.append(("list_objects_v2", Prefix))
        found = [{"Key": key, **self._files[Bucket, key]} for key in self.keys(Bucket, Prefix)]
        items = [{name: item[name] for name in ("Key", "Size", "LastModified", "ETag")} for item in found]
        return {"KeyCount": len(items), "IsTruncated": False, **({"Contents": items} if items else {})}

    def get_paginator(self, _: str) -> Any:
        """Pages of 1,000 names, as the service gives them."""

        def paginate(Bucket: str, Prefix: str = "", **__: Any) -> Iterator[dict[str, Any]]:
            items = self.list_objects_v2(Bucket, Prefix).get("Contents", [])
            for start in range(0, len(items) or 1, 1000):
                page = items[start : start + 1000]
                yield {"KeyCount": len(page), **({"Contents": page} if page else {})}

        return mock.Mock(paginate=paginate)

    def head_object(self, Bucket: str, Key: str, **_: Any) -> dict[str, Any]:
        held = self._find("head_object", Bucket, Key)
        return {
            "ContentLength": held["Size"],
            "LastModified": held["LastModified"],
            "ETag": held["ETag"],
            "Metadata": held.get("Metadata", {}),
        }

    def get_object(self, Bucket: str, Key: str, Range: str = "", **_: Any) -> dict[str, Any]:
        held = self._find("get_object", Bucket, Key)
        first, _dash, last = Range.removeprefix("bytes=").partition("-")
        body = held["Body"][int(first or 0) : int(last) + 1 if last else None]
        about = {name: held[name] for name in ("LastModified", "ETag")}
        stream = StreamingBody(io.BytesIO(body), len(body))
        return {**about, "Body": stream, "ContentLength": len(body), "Metadata": held.get("Metadata", {})}

    def put_object(self, Bucket: str, Key: str, Body: Any = b"", Metadata: Any = None, **more: Any) -> dict[str, Any]:
        self._asked.append(("put_object", Key))
        held = self._files.get((Bucket, Key))
        if self._locked(Bucket, Key):
            raise _error(LOCKED, 409, "PutObject")
        wrong = more.get("IfMatch") and (not held or held["ETag"] != more["IfMatch"])
        if wrong or (more.get("IfNoneMatch") == "*" and held):
            raise _error("PreconditionFailed", 412, "PutObject")
        body = Body.encode() if isinstance(Body, str) else bytes(Body if isinstance(Body, bytes) else Body.read())
        self.put(Bucket, Key, body, Metadata=Metadata or {})
        return {"ETag": self._files[Bucket, Key]["ETag"]}

    def upload_fileobj(self, Fileobj: Any, Bucket: str, Key: str, ExtraArgs: Any = None, **_: Any) -> None:
        self.put_object(Bucket, Key, Fileobj.read(), **(ExtraArgs or {}))

    def upload_file(self, Filename: str, Bucket: str, Key: str, ExtraArgs: Any = None, **_: Any) -> None:
        with open(Filename, "rb") as file:
            self.put_object(Bucket, Key, file.read(), **(ExtraArgs or {}))

    def copy_object(self, Bucket: str, Key: str, CopySource: Any, Metadata: Any = None, **_: Any) -> dict[str, Any]:
        source = (
            CopySource
            if isinstance(CopySource, dict)
            else dict(zip(("Bucket", "Key"), CopySource.split("/", 1), strict=True))
        )
        held = self._find("copy_object", source["Bucket"], source["Key"])
        return self.put_object(Bucket, Key, held["Body"], Metadata or held.get("Metadata"))

    def delete_object(self, Bucket: str, Key: str, **_: Any) -> dict[str, Any]:
        self._asked.append(("delete_object", Key))
        if self._locked(Bucket, Key):
            raise _error(LOCKED, 409, "DeleteObject")
        self._files.pop((Bucket, Key), None)
        return {}

    def delete_objects(self, Bucket: str, Delete: dict[str, Any], **_: Any) -> dict[str, Any]:
        errors = []
        for item in Delete["Objects"]:
            try:
                self.delete_object(Bucket, item["Key"])
            except ClientError:
                errors.append({"Key": item["Key"], "Code": LOCKED, "Message": LOCKED})
        return {"Errors": errors} if errors else {}


@contextmanager
def bucket() -> Iterator[Bucket]:
    """Empty storages for as long as the block runs."""
    files = Bucket()
    settings = {**SETTINGS, "OPS_OUTPUT_DIR": gettempdir()}
    with mock.patch("boto3.client", lambda *_, **__: files), mock.patch.dict("os.environ", settings):
        yield files
