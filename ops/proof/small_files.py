"""A bucket in memory for the small files of _control/ and 06_published/, so that a proof needs no temporary store.

    from ops.proof.small_files import bucket

    with bucket({"_control/state/build.json": [...]}) as files:
        module.main()
        files.json("_control/state/build.json")

It stands in for ingestion.common.r2.storage_client, so the program under proof must call it through its module:
r2.storage_client(). It knows get_object, put_object, delete_object, head_object and list_objects_v2 (also through
get_paginator); every bucket name reaches the same files. A missing file gives the error of the real storage. For the
age, the size or the lock of files, or a program that makes its own client, there is ops/proof/bucket.py.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import io
import json
import os
from typing import Any
from unittest import mock

from botocore.exceptions import ClientError

NAMES = {"STORAGE_LAKEHOUSE_BUCKET_NAME": "lake", "STORAGE_LANDING_BUCKET_NAME": "landing"}
PAGE = 1000


class Files(dict[str, bytes]):
    """The files by name, with the calls of the storage client that the platform uses for small files."""

    class exceptions:
        """The errors as the real client names them."""

        NoSuchKey = ClientError

    def json(self, key: str) -> Any:
        """The content of a JSON file."""
        return json.loads(self[key])

    def _found(self, key: str, action: str) -> bytes:
        if key not in self:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": f"{key} does not exist"}}
                | {"ResponseMetadata": {"HTTPStatusCode": 404}},
                action,
            )
        return self[key]

    def get_object(self, *, Key: str, **_: Any) -> dict[str, Any]:
        """The file."""
        body = self._found(Key, "GetObject")
        return {"Body": io.BytesIO(body), "ContentLength": len(body)}

    def head_object(self, *, Key: str, **_: Any) -> dict[str, Any]:
        """The size of the file."""
        return {"ContentLength": len(self._found(Key, "HeadObject")), "Metadata": {}}

    def put_object(self, *, Key: str, Body: Any, **_: Any) -> dict[str, Any]:
        """Keeps the file."""
        body = Body if isinstance(Body, bytes | str) else Body.read()
        self[Key] = body.encode() if isinstance(body, str) else bytes(body)
        return {}

    def delete_object(self, *, Key: str, **_: Any) -> dict[str, Any]:
        """Removes the file; a missing one is no error."""
        self.pop(Key, None)
        return {}

    def list_objects_v2(self, *, Prefix: str = "", ContinuationToken: str = "", **more: Any) -> dict[str, Any]:
        """One page of the names, in their order; with Delimiter also the folders."""
        names = sorted(name for name in self if name.startswith(Prefix))
        sign = more.get("Delimiter")
        folders: list[str] = []
        if sign:
            deeper = [name for name in names if sign in name[len(Prefix) :]]
            folders = sorted({Prefix + name[len(Prefix) :].split(sign)[0] + sign for name in deeper})
            names = [name for name in names if name not in set(deeper)]
        start = int(ContinuationToken or 0)
        page = names[start : start + PAGE]
        answer: dict[str, Any] = {"KeyCount": len(page), "IsTruncated": start + PAGE < len(names)}
        if page:
            answer["Contents"] = [{"Key": name, "Size": len(self[name])} for name in page]
        if folders:
            answer["CommonPrefixes"] = [{"Prefix": folder} for folder in folders]
        if answer["IsTruncated"]:
            answer["NextContinuationToken"] = str(start + PAGE)
        return answer

    def get_paginator(self, _name: str) -> Files:
        """The pages of list_objects_v2."""
        return self

    def paginate(self, **more: Any) -> Iterator[dict[str, Any]]:
        """All pages."""
        token = ""
        while True:
            page = self.list_objects_v2(ContinuationToken=token, **more)
            yield page
            token = page.get("NextContinuationToken", "")
            if not token:
                return


@contextmanager
def bucket(files: dict[str, Any] | None = None) -> Iterator[Files]:
    """The storage client answers from these files as long as the block runs; bytes stay, all else becomes JSON."""
    held = Files(
        {name: body if isinstance(body, bytes) else json.dumps(body).encode() for name, body in (files or {}).items()}
    )
    with (
        mock.patch("ingestion.common.r2.storage_client", side_effect=lambda *_, **__: held),
        mock.patch.dict(os.environ, NAMES),
    ):
        yield held
