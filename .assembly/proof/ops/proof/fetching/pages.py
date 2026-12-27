"""Scenario check of FETCH-011: a list that changes while it is read is read again.

Written by the architect before the code. It starts landing.extract of ted_notices from outside, on a window of one
or two days; the answers of the publisher are made here. The names inside patterns/pages.py are free. What it relies on:

    a read           all pages of a day from page 1 to the last; a total that differs from page 1 ends the read at once
    3 reads          at most, for a repeated item, a missing item and a changed total alike
    a failed day     stores nothing, the other days go on, and the run prints
                     "2026-12-07, 439 of 440 after 3 reads": the different numbers of the last read, the total of its
                     page 1. The exit code is 1
    each read again  prints one line with the words "new read" and the day
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
from datetime import date
import io
import json
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.publisher import Asked, Publisher, answer

PROVES = ["ingestion/to_landing/ted_notices/extract.py", "ingestion/to_landing/patterns/pages.py"]
API = "https://api.ted.europa.eu/v3/notices/search"
DAY = "2026-12-07"
SIZE = 250


def good(total: int) -> list[tuple[int, list[int]]]:
    """The pages of one read without a fault: the total and the numbers on each page."""
    return [(total, list(range(start, min(start + SIZE, total)))) for start in range(0, max(total, 1), SIZE)]


def doubled(total: int) -> list[tuple[int, list[int]]]:
    """One number stands on two pages, so another is missing."""
    pages = good(total)
    pages[1][1][0] = 0
    return pages


def short(total: int) -> list[tuple[int, list[int]]]:
    """The last page has one item less."""
    pages = good(total)
    pages[-1][1].pop()
    return pages


def changed(total: int) -> list[tuple[int, list[int]]]:
    """From page 2 on the total is higher by one."""
    return [pages if n == 0 else (total + 1, pages[1]) for n, pages in enumerate(good(total))]


class Run:
    """One run of the source; `reads` are the reads of each day, the last one again and again."""

    def __init__(self, reads: dict[str, list[list[tuple[int, list[int]]]]]) -> None:
        from ingestion.to_landing.ted_notices import extract as ted

        self.reads = reads
        self.asked: dict[str, list[int]] = {day: [] for day in reads}
        printed = io.StringIO()
        days = sorted(date.fromisoformat(day) for day in reads)
        with Files() as files, Publisher({API: self.answer}), contextlib.redirect_stdout(printed):
            with mock.patch.object(ted, "WINDOW_START", days[0]):
                self.code = ted.extract(100_000, last=days[-1])
            self.stored = {
                day: sum(f"day_{day.replace('-', '')}_p" in one["entity"] for one in files.receipts("ted_notices"))
                for day in reads
            }
        self.printed = printed.getvalue()

    def answer(self, asked: Asked) -> Any:
        """The page the program asks for, in the read that is due."""
        wanted = json.loads(asked.body)
        text = wanted["query"].rsplit("=", 1)[1]
        day, page = f"{text[:4]}-{text[4:6]}-{text[6:]}", wanted["page"]
        self.asked[day].append(page)
        reads = self.reads[day]
        read = reads[min(self.asked[day].count(1), len(reads)) - 1]
        total, numbers = read[page - 1]
        notices = [{"publication-number": f"{number}-2026"} for number in numbers]
        return answer(200, json.dumps({"notices": notices, "totalNoticeCount": total, "timedOut": False}))

    def result(self, day: str = DAY) -> str:
        """How the day ended."""
        reads = self.asked[day].count(1)
        if self.stored[day]:
            pages = len(self.reads[day][min(reads, len(self.reads[day])) - 1])
            if self.stored[day] != pages:
                return f"{self.stored[day]} of {pages} pages stored"
            if self.printed.count("new read") != reads - 1:
                return f"{reads} reads and not one line for each new one: {self.printed}"
            return f"stored after {reads} reads" if self.code == 0 else f"stored, ended with {self.code}"
        words = f"{day}, 439 of 440 after {reads} reads"
        return f"failed: {words}" if self.code == 1 and words in self.printed else f"{reads} reads: {self.printed}"


def one(*reads: list[tuple[int, list[int]]], say: Callable[[Run], Any] = Run.result) -> Any:
    """What `say` makes of a run on one day."""
    return say(Run({DAY: list(reads)}))


def again(run: Run) -> str:
    """The day was read anew from page 1, right after the page with the other total."""
    good_order = run.asked[DAY] == [1, 2, 1, 2, 3] and "new read" in run.printed
    return "new read" if good_order and run.result() == "stored after 2 reads" else f"pages {run.asked[DAY]}"


def two_days() -> str:
    """The first day never becomes complete, the second is good."""
    run = Run({DAY: [doubled(440)], "2026-12-08": [good(10)]})
    return f"{run.result()}; {run.stored['2026-12-08']} page of the next day"


def main() -> int:
    """All scenarios of FETCH-011."""
    cases = Cases()
    cases.same(
        "S-FETCH-011-1",
        "read 1: 439 of 440, read 2: 440 of 440",
        found=lambda: one(doubled(440), good(440)),
        expected="stored after 2 reads",
    )
    cases.same(
        "S-FETCH-011-1",
        "one item missing",
        found=lambda: one(short(440), good(440)),
        expected="stored after 2 reads",
    )
    cases.same(
        "S-FETCH-011-1",
        "the third read is complete",
        found=lambda: one(doubled(440), short(440), good(440)),
        expected="stored after 3 reads",
    )
    cases.same("S-FETCH-011-1", "a good list", found=lambda: one(good(440)), expected="stored after 1 reads")
    cases.same("S-FETCH-011-1", "an empty day", found=lambda: one(good(0)), expected="stored after 1 reads")
    cases.same(
        "S-FETCH-011-2",
        "439, 439, 439 of 440",
        found=lambda: one(doubled(440), doubled(440), doubled(440), good(440)),
        expected="failed: 2026-12-07, 439 of 440 after 3 reads",
    )
    cases.same(
        "S-FETCH-011-2",
        "the other day is stored",
        found=two_days,
        expected="failed: 2026-12-07, 439 of 440 after 3 reads; 1 page of the next day",
    )
    cases.same(
        "S-FETCH-011-3",
        "440 then 441",
        found=lambda: one(changed(510), good(511), say=again),
        expected="new read",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
