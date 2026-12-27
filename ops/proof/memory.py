"""An object store in the memory of the proof: quicker than ops/proof/store.py when no table is needed.

    from ops.proof.memory import Memory

    with Memory({"_control/health.json": {"made": "2026-12-27T14:47Z"}}) as store:
        store.fail("PutObject", times=4)
        ...
        store.json("_control/health.json")

Every client made by boto3 in this process works on it, with the settings of the temporary store. The keys are those of
all buckets together. Waiting (time.sleep) takes no time; `store.waits` holds the seconds that were asked for.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from datetime import UTC, datetime
import hashlib
import io
import json
import os
from typing import Any
from unittest import mock

from botocore.client import BaseClient
from botocore.exceptions import ClientError

from ops.proof.store import SETTINGS

PAGE = 1000  # keys in one answer of a list


class Memory(AbstractContextManager["Memory"]):
    """The objects as `objects[key]`; `asked` holds the name and the key of every request."""

    def __init__(self, files: dict[str, Any] | None = None) -> None:
        self.objects: dict[str, bytes] = {}
        self.asked: list[tuple[str, str]] = []
        self.waits: list[float] = []
        self._detail: dict[str, dict[str, Any]] = {}
        self._faults: dict[str, list[int]] = {}
        self._patches: list[Any] = [
            mock.patch.object(BaseClient, "_make_api_call", lambda client, name, given: self._ask(client, name, given)),
            mock.patch("time.sleep", self.waits.append),
            mock.patch.dict(os.environ, SETTINGS),
        ]
        for key, value in (files or {}).items():
            self.put(key, value)

    def __enter__(self) -> Memory:
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *_: object) -> None:
        for patch in reversed(self._patches):
            patch.stop()

    def put(self, key: str, value: Any) -> None:
        """Puts bytes, a text or, as JSON, anything else."""
        if not isinstance(value, bytes):
            value = (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)).encode()
        self.objects[key] = value

    def json(self, key: str) -> Any:
        """The content of a JSON file; "no file <key>" when there is none."""
        return json.loads(self.objects[key]) if key in self.objects else f"no file {key}"

    def keys(self, prefix: str = "") -> list[str]:
        """All keys that begin with the text."""
        return sorted(key for key in self.objects if key.startswith(prefix))

    def fail(self, operation: str, times: int = 1_000_000, status: int = 503) -> None:
        """The next requests of this name ("PutObject", "GetObject", "ListObjectsV2", "*") get this error."""
        self._faults[operation] = [status] * min(times, 1_000_000)

    def _ask(self, client: Any, name: str, given: dict[str, Any]) -> dict[str, Any]:
        """The answer; a missing file raises the error that the client itself knows as NoSuchKey."""
        try:
            return self._answer(name, given)
        except ClientError as fault:
            if fault.response["Error"]["Code"] == "NoSuchKey":
                raise client.exceptions.NoSuchKey(fault.response, name) from None
            raise

    def _answer(self, name: str, given: dict[str, Any]) -> dict[str, Any]:
        key = str(given.get("Key", given.get("Prefix", "")))
        self.asked.append((name, key))
        for operation in (name, "*"):
            if self._faults.get(operation):
                raise _error(name, self._faults[operation].pop(), "ServiceUnavailable")
        found = getattr(self, f"_{name}", None)
        if found is None:
            raise NotImplementedError(f"ops/proof/memory.py does not know the request {name}")
        return {"ResponseMetadata": {"HTTPStatusCode": 200}, **found(key, given)}

    def _head(self, name: str, key: str) -> dict[str, Any]:
        if key not in self.objects:
            raise _error(name, 404, "NoSuchKey" if name == "GetObject" else "404")
        body = self.objects[key]
        return {
            "ContentLength": len(body),
            "ETag": _tag(body),
            "LastModified": datetime(2026, 1, 1, tzinfo=UTC),
            "Metadata": {},
            **self._detail.get(key, {}),
        }

    def _HeadObject(self, key: str, _: dict[str, Any]) -> dict[str, Any]:
        return self._head("HeadObject", key)

    def _GetObject(self, key: str, given: dict[str, Any]) -> dict[str, Any]:
        head = self._head("GetObject", key)
        return {**head, "Body": _Body(self.objects[key])}

    def _PutObject(self, key: str, given: dict[str, Any]) -> dict[str, Any]:
        there = self.objects.get(key)
        wrong_tag = "IfMatch" in given and (there is None or _tag(there) != given["IfMatch"])
        if wrong_tag or ("IfNoneMatch" in given and there is not None):
            raise _error("PutObject", 412, "PreconditionFailed")
        body = given.get("Body", b"")
        body = body.read() if hasattr(body, "read") else body
        self.objects[key] = body.encode() if isinstance(body, str) else bytes(body)
        self._detail[key] = {"Metadata": given.get("Metadata", {})}
        return {"ETag": _tag(self.objects[key])}

    def _CopyObject(self, key: str, given: dict[str, Any]) -> dict[str, Any]:
        source = given["CopySource"]
        origin = source["Key"] if isinstance(source, dict) else source.split("/", 1)[1]
        self._head("CopyObject", origin)
        self.objects[key] = self.objects[origin]
        return {}

    def _DeleteObject(self, key: str, _: dict[str, Any]) -> dict[str, Any]:
        self.objects.pop(key, None)
        return {}

    def _DeleteObjects(self, _: str, given: dict[str, Any]) -> dict[str, Any]:
        if len(given["Delete"]["Objects"]) > PAGE:
            raise _error("DeleteObjects", 400, "MalformedXML")
        for item in given["Delete"]["Objects"]:
            self.objects.pop(item["Key"], None)
        return {"Deleted": given["Delete"]["Objects"]}

    def _ListObjectsV2(self, prefix: str, given: dict[str, Any]) -> dict[str, Any]:
        after = given.get("ContinuationToken", given.get("StartAfter", ""))
        cut = given.get("Delimiter", "")
        keys, folders = [], set()
        for key in self.keys(prefix):
            rest = key[len(prefix) :]
            if cut and cut in rest:
                folders.add(prefix + rest.split(cut)[0] + cut)
            elif key > after:
                keys.append(key)
        most = min(given.get("MaxKeys", PAGE), PAGE)
        shown = [{"Key": key, "Size": len(self.objects[key]), **_dated(self._head("", key))} for key in keys[:most]]
        answer: dict[str, Any] = {"KeyCount": len(shown), "IsTruncated": len(keys) > most}
        if shown:
            answer["Contents"] = shown
        if folders:
            answer["CommonPrefixes"] = [{"Prefix": folder} for folder in sorted(folders)]
        if answer["IsTruncated"]:
            answer["NextContinuationToken"] = keys[most - 1]
        return answer


class _Body(io.BytesIO):
    """The body of an answer, with the two ways of reading that botocore adds."""

    def iter_chunks(self, chunk_size: int = 1024) -> Any:
        return iter(lambda: self.read(chunk_size), b"")

    def iter_lines(self) -> Any:
        return iter(self.read().splitlines())


def _tag(body: bytes) -> str:
    return f'"{hashlib.md5(body, usedforsecurity=False).hexdigest()}"'


def _dated(head: dict[str, Any]) -> dict[str, Any]:
    return {name: head[name] for name in ("ETag", "LastModified")}


def _error(operation: str, status: int, code: str) -> ClientError:
    answer: Any = {"Error": {"Code": code, "Message": code}, "ResponseMetadata": {"HTTPStatusCode": status}}
    return ClientError(answer, operation)
