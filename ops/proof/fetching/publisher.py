"""Scenario check of FETCH-001, with a server on this machine: the allowed speed and an answer 404 as they are.

Written by the architect before the code. The other scenarios stand in ops/proof/fetching/asking.py; servers for other
checks stand in ops/proof/publisher.py. It uses the names of ingestion/to_landing/patterns/http.py agreed in
.assembly/agreed/: ask() and PublisherError.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import threading
import time
from typing import Any

from ops.proof.cases import Cases

PROVES = ["ingestion/to_landing/patterns/http.py"]


@contextmanager
def server(status: int) -> Iterator[tuple[str, list[float]]]:
    """A server that always gives this answer; its address and the times at which it was asked."""
    times: list[float] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            times.append(time.monotonic())
            self.send_response(status)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *_: Any) -> None:
            """Prints nothing."""

    running = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{running.server_port}/a.csv", times
    finally:
        running.shutdown()
        running.server_close()


def http() -> Any:
    """The program under proof."""
    return importlib.import_module("ingestion.to_landing.patterns.http")


def ten() -> str:
    """10 requests at 2 a second."""
    with server(200) as (url, times):
        for _ in range(10):
            http().ask(url, requests_per_second=2.0)
        taken = times[-1] - times[0]
    return "4.5 s or more" if len(times) == 10 and 4.45 <= taken < 7 else f"{len(times)} requests in {taken:.2f} s"


def missing() -> str:
    """An address that is not there."""
    with server(404) as (url, times):
        try:
            http().ask(url)
        except http().PublisherError as fault:
            return f"{len(times)} try, {str(fault).replace(url, 'the address')}"
    return "no error"


def main() -> int:
    """Two scenarios of FETCH-001."""
    cases = Cases()
    cases.same("S-FETCH-001-5", "10 requests", found=ten, expected="4.5 s or more")
    cases.same("S-FETCH-001-6", "404", found=missing, expected="1 try, the address answered 404")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
