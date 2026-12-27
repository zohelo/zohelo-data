"""Scenario check of FETCH-003: a file is asked for with the mark of the last copy.

Written by the architect before the code. It starts the shared way of fetching (bulk_file.main) from outside; the
names inside patterns/changed_since.py are free. What it relies on:

    the marks        stand in the receipt where they stand today: detail.http.etag and detail.http.last_modified. With
                     an ETag the request has If-None-Match, else If-Modified-Since, exactly as the server wrote it
    another address  the marks of the last copy are sent only to the address it came from (source_url of the receipt)
    answer 304       the outcome of the file is "checked, nothing new" in the summary the step prints, and nothing is
                     stored. The step ends with 0

landing_write.py stores for sources with code of their own; no scenario asks for another behaviour there.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import io
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.publisher import Asked, Publisher, answer

PROVES = ["ingestion/to_landing/patterns/bulk_file.py", "ingestion/to_landing/patterns/changed_since.py"]
SOURCE = "proof_marks"
URL = "https://x.example/a.csv"
TIME = "Thu, 24 Dec 2026 12:00:00 GMT"
MARKS = ("If-None-Match", "If-Modified-Since")
OLD, NEW = b"day;value\n1;5\n", b"day;value\n1;5\n2;6\n"


def careful(asked: Asked) -> Any:
    """A server that knows its marks and still has the old file."""
    known = asked.headers.get("If-None-Match") == '"abc"' or asked.headers.get("If-Modified-Since") == TIME
    return answer(304) if known else answer(200, OLD, ETag='"abc"', Last_Modified=TIME)


class Run:
    """One run on a store that holds one copy; `kept` is what its receipt says about the answer of the server."""

    def __init__(self, server: Any, kept: dict[str, Any] | None, url: str = URL, runs: int = 1) -> None:
        from ingestion.to_landing.patterns import bulk_file

        printed = io.StringIO()
        with Files() as files, Publisher({URL: server}) as publisher:
            if kept is not None:
                detail = {"pattern": "bulk_file", "format": "raw", **kept}
                stamp = "20261224T120000Z"
                more = {"source_url": url, "final_url": url}
                files.land(SOURCE, "a", OLD, version=stamp, ingested=stamp, detail=detail, receipt=more)
            before = len(files.receipts(SOURCE))
            with contextlib.redirect_stdout(printed):
                for _ in range(runs):
                    spec = {"entity": "a", "url": URL, "format": "raw"}
                    self.code = bulk_file.main(SOURCE, "load", specs=[spec])
            self.receipts = files.receipts(SOURCE)
            self.new = len(self.receipts) - before
            self.asked = publisher.asked
        lines = [line for line in printed.getvalue().splitlines() if line.startswith('{"files"')]
        self.outcome = json.loads(lines[-1])["files"][0]["outcome"]

    def marks(self) -> str:
        """The marks the last request carried."""
        sent = [f"{name}: {self.asked[-1].headers[name]}" for name in MARKS if name in self.asked[-1].headers]
        return "; ".join(sent) or "no mark"


def http(**marks: str) -> dict[str, Any]:
    """The part of a receipt with these marks."""
    return {"http": {"content_type": "text/csv", "etag": None, "last_modified": None, **marks}}


def say(run: Run, words: Callable[[Run], str]) -> str:
    """The words, with the exit code when the run did not end well."""
    return words(run) if run.code == 0 else f"ended with {run.code}"


def state(run: Run) -> str:
    """What was stored and what the step says about it."""
    return say(run, lambda r: f'{r.new} files stored, state "{r.outcome}"')


def ignored() -> str:
    """The server is asked with the mark and sends the same bytes all the same."""
    run = Run([answer(200, OLD)], http(etag='"abc"'))
    return f"{run.marks()}: {run.new} files stored, {run.outcome}"


def without() -> str:
    """The first run finds a receipt without marks and a new file, the second uses what the first one kept."""
    run = Run([answer(200, NEW, ETag='"new"'), answer(304)], {}, runs=2)
    first = [name for name in MARKS if name in run.asked[0].headers]
    kept = run.receipts[-1]["detail"]["http"]["etag"]
    good = not first and run.new == 1 and kept == '"new"' and run.marks() == 'If-None-Match: "new"'
    return "full download, new receipt with ETag" if good else f"{first} {run.new} {kept} {run.marks()}"


def main() -> int:
    """All scenarios of FETCH-003."""
    cases = Cases()
    both = http(etag='"abc"', last_modified=TIME)
    cases.same(
        "S-FETCH-003-1",
        "304",
        found=lambda: state(Run(careful, both)),
        expected='0 files stored, state "checked, nothing new"',
    )
    cases.same(
        "S-FETCH-003-1",
        "the mark of the request",
        found=lambda: Run(careful, http(etag='"abc"')).marks(),
        expected='If-None-Match: "abc"',
    )
    cases.same(
        "S-FETCH-003-1",
        "a changed file is stored",
        found=lambda: state(Run([answer(200, NEW, ETag='"new"')], both)),
        expected='1 files stored, state "landed_changed"',
    )
    cases.same(
        "S-FETCH-003-1",
        "the last copy came from another address",
        found=lambda: Run(careful, both, url="https://x.example/2025.csv").marks(),
        expected="no mark",
    )
    cases.same(
        "S-FETCH-003-2",
        "Last-Modified: Thu, 24 Dec 2026 12:00:00 GMT",
        found=lambda: Run(careful, http(last_modified=TIME)).marks(),
        expected="If-Modified-Since: Thu, 24 Dec 2026 12:00:00 GMT",
    )
    cases.same(
        "S-FETCH-003-3",
        "same SHA-256",
        found=ignored,
        expected='If-None-Match: "abc": 0 files stored, unchanged',
    )
    cases.same(
        "S-FETCH-003-4",
        "no ETag kept",
        found=without,
        expected="full download, new receipt with ETag",
    )
    cases.same(
        "S-FETCH-003-4",
        "nothing stored yet",
        found=lambda: f"{state(Run(careful, None))}, {Run(careful, None).marks()}",
        expected='1 files stored, state "landed_new", no mark',
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
