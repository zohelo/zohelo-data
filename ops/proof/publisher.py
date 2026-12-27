"""Stands in for the servers of publishers, so that a check asks no other machine and never waits.

    with Publisher({"https://x.example/a.csv": [answer(503), answer(200, b"a;b")]}) as publisher:
        run_the_source()
    publisher.asked      every request in its order: method, url, headers, body, timeout, verify and its time
    publisher.pauses()   the seconds between one request and the next
    publisher.waited     every single time.sleep

The answers of an address are given in turn and the last one again and again; instead of a list it may be a function
that gets the request. An address without an answer is answered with 404, its robots.txt with an empty file. Every
request of the package requests ends here, also one of a session of its own. The clock (time.sleep and time.monotonic,
called through the module `time`) runs only while somebody sleeps.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
import io
import itertools
import threading
import time
from typing import Any, NamedTuple
from unittest import mock

import requests
from requests.adapters import HTTPAdapter
from urllib3 import HTTPHeaderDict, HTTPResponse

ROBOTS = "/robots.txt"


class Answer(NamedTuple):
    """What a server answers."""

    status: int
    body: bytes
    headers: dict[str, str]


class Asked(NamedTuple):
    """One request as it left the program."""

    method: str
    url: str
    headers: dict[str, str]
    body: bytes
    timeout: Any
    verify: Any
    at: float


Answers = list[Any] | Callable[[Asked], Any]


def answer(status: int = 200, body: bytes | str = b"", **headers: str) -> Answer:
    """An answer; the name of a header is written with _ for -: answer(429, Retry_After="120")."""
    raw = body.encode() if isinstance(body, str) else body
    return Answer(status, raw, {name.replace("_", "-"): value for name, value in headers.items()})


class Publisher(AbstractContextManager["Publisher"]):
    """All servers a check needs, for as long as the block runs."""

    now = 1_000_000.0  # the clock goes on from one Publisher to the next and never back

    def __init__(self, answers: dict[str, Answers]) -> None:
        self.answers = answers
        self.asked: list[Asked] = []
        self.waited: list[float] = []
        self._given: dict[str, int] = {}
        self._lock = threading.RLock()
        self._patches: list[Any] = []

    def __enter__(self) -> Publisher:
        publisher = self

        def send(adapter: HTTPAdapter, request: requests.PreparedRequest, **options: Any) -> requests.Response:
            return publisher._send(adapter, request, options)

        self._patches = [
            mock.patch.object(HTTPAdapter, "send", send),
            mock.patch.object(time, "sleep", self._sleep),
            mock.patch.object(time, "monotonic", lambda: Publisher.now),
        ]
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *_: object) -> None:
        for patch in reversed(self._patches):
            patch.stop()

    def _sleep(self, seconds: float) -> None:
        with self._lock:
            self.waited.append(seconds)
            Publisher.now += seconds

    def _send(self, adapter: HTTPAdapter, request: requests.PreparedRequest, options: dict[str, Any]) -> Any:
        url, body = str(request.url), request.body or b""
        with self._lock:
            asked = Asked(
                str(request.method),
                url,
                {name: _text(value) for name, value in (request.headers or {}).items()},
                body.encode() if isinstance(body, str) else bytes(body),
                options.get("timeout"),
                options.get("verify", True),
                Publisher.now,
            )
            self.asked.append(asked)
            found = self._answer(asked)
        if isinstance(found, BaseException):
            raise found
        raw = HTTPResponse(
            body=io.BytesIO(b"" if request.method == "HEAD" else found.body),
            headers=HTTPHeaderDict({"Content-Length": str(len(found.body)), **found.headers}),
            status=found.status,
            preload_content=False,
            request_method=request.method,
        )
        return adapter.build_response(request, raw)

    def _answer(self, asked: Asked) -> Any:
        listed = self.answers.get(asked.url)
        if listed is None:
            return answer(200 if asked.url.endswith(ROBOTS) else 404)
        if callable(listed):
            return listed(asked)
        place = self._given.get(asked.url, 0)
        self._given[asked.url] = place + 1
        return listed[min(place, len(listed) - 1)]

    def urls(self, robots: bool = False) -> list[str]:
        """The addresses in the order in which they were asked for, without robots.txt unless `robots`."""
        return [one.url for one in self.asked if robots or not one.url.endswith(ROBOTS)]

    def pauses(self) -> list[float]:
        """The seconds between one request and the next."""
        times = [one.at for one in self.asked]
        return [round(after - before, 3) for before, after in itertools.pairwise(times)]


def _text(value: Any) -> str:
    return value.decode("latin-1") if isinstance(value, bytes) else str(value)


@contextmanager
def rules_of(source: str) -> Iterator[None]:
    """The rules of ingestion/to_landing/patterns/http.py for this source, as long as the block runs."""
    from ingestion.to_landing.patterns import http

    with mock.patch.object(requests.Session, "send", requests.Session.send):
        http.enforce(source)
        yield
