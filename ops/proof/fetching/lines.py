"""Scenario check of FETCH-008: up to 10 broken lines are left out and counted.

Written by the architect before the code. It lets the shared way of fetching (bulk_file.main) reduce and store a file
of companies_house, the way `reduce: companies_house` does. The names inside patterns/lines.py are free. What it
relies on:

    a broken line    a line with another number of fields than the header; empty lines keep their own rule of today
    its number       counted from 1, the header is line 1
    the receipt      has detail.left_out {"count": 1, "lines": [17]}; a file without a broken line has no such entry
    the run          prints "line 17: 12 of 13 fields" for each line left out, and never what stands in the line
    11 broken lines  end the run with "refused: 11 broken lines, the limit is 10"; the number is that of the whole file
    reduce_landing   can still be called with the bytes alone and gives the bytes
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
from typing import Any
import zipfile

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.publisher import Publisher, answer

PROVES = [
    "ingestion/to_landing/patterns/bulk_file.py",
    "ingestion/to_landing/patterns/file_check.py",
    "ingestion/to_landing/patterns/lines.py",
    "ingestion/to_landing/companies_house/__init__.py",
]
SOURCE = "companies_house"
URL = "https://x.example/companies.zip"
PERSON = "Jan Kowalski"


def packed(lines: list[list[str]]) -> bytes:
    """The ZIP with one CSV as the publisher sends it."""
    text, body = io.StringIO(), io.BytesIO()
    csv.writer(text, lineterminator="\n").writerows(lines)
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr("BasicCompanyData.csv", text.getvalue())
    return body.getvalue()


class Run:
    """One run on a file of 1,000 lines; `broken` gives the lines that have another number of fields."""

    def __init__(self, broken: dict[int, int], empty: int = 0) -> None:
        from ingestion.to_landing.companies_house import COLUMNS
        from ingestion.to_landing.patterns import bulk_file

        lines = [list(COLUMNS)]
        for number in range(2, 1001):
            line = [f"{PERSON} {number}", *(f"v{n}" for n in range(1, 13)), "more", "more"]
            lines.append([] if number == empty else line[: broken.get(number, 13)])
        printed = io.StringIO()
        spec = {"entity": "companies", "url": URL, "format": "zip", "reduce": SOURCE}
        with Files() as files, Publisher({URL: [answer(200, packed(lines))]}):
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
                try:
                    self.code = bulk_file.main(SOURCE, "load", specs=[spec])
                except Exception as fault:
                    self.code = 1
                    print(f"{type(fault).__name__}: {fault}")
            self.keys = files.keys("01_landing/")
            self.detail: dict[str, Any] = files.receipts(SOURCE)[0]["detail"] if self.keys else {}
            self.stored = files.read(next(k for k in self.keys if k.endswith(".zip"))) if self.keys else b""
        self.printed = printed.getvalue()

    def lines(self) -> int:
        """How many lines the stored file has."""
        with zipfile.ZipFile(io.BytesIO(self.stored)) as archive:
            return len(archive.read(archive.namelist()[0]).decode().splitlines())

    def counted(self) -> str:
        """What the receipt says about the lines left out."""
        return json.dumps(self.detail.get("left_out"), separators=(",", ":"))

    def end(self) -> str:
        """Stored with a count, or refused with the reason."""
        if self.keys:
            return (
                f"stored, count {(self.detail.get('left_out') or {}).get('count')}" if not self.code else "ended with 1"
            )
        start = self.printed.find("refused: ")
        return self.printed[start:].splitlines()[0].rstrip('"}]') if start >= 0 else f"nothing stored: {self.printed}"


def kept(run: Run) -> str:
    """The lines of the stored file and its receipt."""
    return f'{run.lines()} lines, "left_out":{run.counted()}'


def words() -> str:
    """The message about line 17, when nothing of any line is printed."""
    run = Run({17: 12, 30: 14})
    if PERSON in run.printed:
        return "the content of a line is printed"
    good = "line 17: 12 of 13 fields" in run.printed and "line 30: 14 of 13 fields" in run.printed
    return '"line 17: 12 of 13 fields"' if good else run.printed


def silent() -> str:
    """A refused file prints no content either."""
    run = Run(dict.fromkeys(range(20, 31), 12))
    return "printed" if PERSON in run.printed else "not printed"


def main() -> int:
    """All scenarios of FETCH-008."""
    cases = Cases()
    cases.same(
        "S-FETCH-008-1",
        "line 17 broken",
        found=lambda: kept(Run({17: 12})),
        expected='999 lines, "left_out":{"count":1,"lines":[17]}',
    )
    cases.same(
        "S-FETCH-008-1",
        "lines 5 and 1000 broken, line 9 empty",
        found=lambda: kept(Run({5: 1, 1000: 15}, empty=9)),
        expected='997 lines, "left_out":{"count":2,"lines":[5,1000]}',
    )
    cases.same("S-FETCH-008-1", "none", found=lambda: kept(Run({})), expected='1000 lines, "left_out":null')
    cases.same(
        "S-FETCH-008-2",
        "10 broken",
        found=lambda: Run(dict.fromkeys(range(20, 30), 12)).end(),
        expected="stored, count 10",
    )
    cases.same(
        "S-FETCH-008-3",
        "11 broken",
        found=lambda: Run(dict.fromkeys(range(20, 31), 12)).end(),
        expected="refused: 11 broken lines, the limit is 10",
    )
    cases.same(
        "S-FETCH-008-3",
        "12 broken",
        found=lambda: Run(dict.fromkeys(range(20, 32), 14)).end(),
        expected="refused: 12 broken lines, the limit is 10",
    )
    cases.same(
        "S-FETCH-008-4",
        'line 17: "Jan Kowalski;..."',
        found=words,
        expected='"line 17: 12 of 13 fields"',
    )
    cases.same("S-FETCH-008-4", "a refused file", found=silent, expected="not printed")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
