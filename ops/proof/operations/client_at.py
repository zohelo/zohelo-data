"""Scenario check of OPER-050: the one place for the storage can open another one.

Written by the architect before the code. Settled here, in ingestion/common/r2_parts/files.py:

    def client_at(endpoint: str, key_id: str, key: str, max_pool_connections: int = 10, throttle: Throttle = THROTTLE):
        # The S3 client for any address and keys: THROTTLE on every operation and create-only writes to Landing.

storage_client keeps its two parameters and its docstring and only calls client_at with the three settings of today.
Both check the settings no earlier than when they are called.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
import importlib
import os
import re
from typing import Any
from unittest import mock
from urllib.parse import unquote, urlsplit

from botocore.awsrequest import AWSResponse
from botocore.httpsession import URLLib3Session

from ops.proof.cases import Cases
from ops.proof.store import SETTINGS

PROVES = ["ingestion/common/r2_parts/files.py"]
A, B = "https://a.store.example", "https://b.store.example"


class _Raw:
    """The body of an answer as urllib3 gives it."""

    def __init__(self, body: bytes) -> None:
        self.body = body

    def stream(self, *_: Any, **__: Any) -> Any:
        """All bytes at once."""
        yield self.body

    def read(self, *_: Any, **__: Any) -> bytes:
        """The bytes once, then nothing."""
        body, self.body = self.body, b""
        return body


class Wire(AbstractContextManager["Wire"]):
    """Every address of a storage: files by server and path, requests in order, and answers "too many requests"."""

    def __init__(self, busy: int = 0) -> None:
        self.files: dict[str, dict[str, bytes]] = {}
        self.asked: list[tuple[str, str, str, dict[str, str]]] = []
        self.busy, self.waits = busy, []  # type: tuple[int, list[float]]
        self._patches: list[Any] = [
            mock.patch.object(URLLib3Session, "send", lambda _, request: self.answer(request)),
            mock.patch("time.sleep", self.waits.append),
            mock.patch.dict(os.environ, {**SETTINGS, "STORAGE_ENDPOINT_URL": A}),
        ]

    def __enter__(self) -> Wire:
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *_: object) -> None:
        for patch in reversed(self._patches):
            patch.stop()

    def answer(self, request: Any) -> AWSResponse:
        """What the server says to one request."""
        address = urlsplit(request.url)
        server, path = f"{address.scheme}://{address.netloc}", unquote(address.path)
        words = {str(k).lower(): v.decode() if isinstance(v, bytes) else str(v) for k, v in request.headers.items()}
        self.asked.append((request.method, server, path, words))
        files = self.files.setdefault(server, {})
        if self.busy:
            self.busy -= 1
            return AWSResponse(request.url, 429, {}, _Raw(b"<Error><Code>TooManyRequests</Code></Error>"))
        if request.method == "PUT":
            body = request.body
            body = body.read() if hasattr(body, "read") else body or b""
            files[path] = _plain(body) if "aws-chunked" in words.get("content-encoding", "") else body
            return AWSResponse(request.url, 200, {"ETag": '"1"'}, _Raw(b""))
        if path not in files:
            return AWSResponse(request.url, 404, {}, _Raw(b"<Error><Code>NoSuchKey</Code></Error>"))
        length = {"Content-Length": str(len(files[path]))}
        return AWSResponse(request.url, 200, length, _Raw(files[path]))


def _plain(body: bytes) -> bytes:
    """The content of a body sent in pieces, each with its length in a line before it."""
    whole = b""
    while body:
        size, _, body = body.partition(b"\r\n")
        length = int(size.split(b";")[0], 16)
        if not length:
            break
        whole, body = whole + body[:length], body[length + 2 :]
    return whole


def files() -> Any:
    """The module of the issue."""
    return importlib.import_module("ingestion.common.r2_parts.files")


def second() -> str:
    """A file written into the second store: what each of the two gives back."""
    with Wire() as wire:
        client = files().client_at(B, "key-b", "word-b")
        client.put_object(Bucket="lake", Key="a", Body=b"one")
        back = client.get_object(Bucket="lake", Key="a")["Body"].read().decode()
        found = [server for server, held in wire.files.items() if held]
        signed = all("Credential=key-b/" in words["authorization"] for *_, words in wire.asked)
    return f"{back} from B; stands in {', '.join(found)}; signed with the key of B: {signed}"


def of_today() -> str:
    """The address and the key of the client of today, on the wire, and how often client_at made it."""
    with Wire() as wire, mock.patch.object(files(), "client_at", wraps=files().client_at) as made:
        files().storage_client().put_object(Bucket="lake", Key="a", Body=b"one")
        _, server, path, words = wire.asked[0]
        key = re.search(r"Credential=([^/]+)/", words["authorization"])
    right = key is not None and key[1] == SETTINGS["STORAGE_WRITE_ACCESS_KEY"]
    return f"{server}{path}, key of the settings: {right}, made by client_at: {made.call_count}"


def busy() -> str:
    """The tries of one write when the storage has no time at first."""
    with Wire(busy=1) as wire:
        files().client_at(B, "key-b", "word-b").put_object(Bucket="lake", Key="a", Body=b"one")
        waited = "waited" if wire.waits and max(wire.waits) > 0 else "did not wait"
        return f"{len(wire.files[B])} file, {len(wire.asked)} tries, {waited}"


def landing() -> str:
    """The header that keeps a file in Landing from being overwritten."""
    with Wire() as wire:
        files().client_at(B, "key-b", "word-b").put_object(Bucket="lake", Key="01_landing/x/raw/1", Body=b"one")
        return wire.asked[0][3].get("if-none-match", "missing")


def main() -> int:
    """All scenarios of OPER-050."""
    cases = Cases()
    stands = f"one from B; stands in {B}; signed with the key of B: True"
    cases.same("S-OPER-050-1", "a file through client_at", found=second, expected=stands)
    today = f"{A}/lake/a, key of the settings: True, made by client_at: 1"
    cases.same("S-OPER-050-2", "the client of today", found=of_today, expected=today)
    cases.same("S-OPER-050-3", "too many requests once", found=busy, expected="1 file, 2 tries, waited")
    cases.same("S-OPER-050-3", "a file in Landing is only made", found=landing, expected="*")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
