"""Scenario check of FETCH-029: a page without the expected file is a failure that shows what was seen.

Written by the architect before the code. The pages come from ops/proof/publisher.py and the stored files from
ops/proof/files.py, so no other machine is asked. What it relies on:

    how a run fails      it prints one line that begins with "failed: " and ends with an error or a code other than 0
    a file of the page   a link whose last part has an ending like .xlsx, .csv, .zip or .pdf; its name is that last
                         part without %-signs. Endings of pages (.html, .htm, .php, .aspx, .jsp) do not count
    files, none known    "<n> files, none known: name1.xlsx, name2.xlsx, ..." with at most 20 names in the order of the
                         page; when there are more, " and <rest> more" follows the last name
    no file at all       "<address> answered <status>, <n> links", where <n> counts all links of the page
    no file held yet     the source has nothing in Landing: "first run, nothing found: " stands before the same words
    zus_psz              fails like this only when none of its pages has a known file; the line names all files of all
                         its pages, and when there is none, the address, answer and links of every page
    a file marked optional (the current year) and `missing_ok` stay what they are today: no failure
    sdds_calendar        the summary it prints also names the files of the page that are not a calendar
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.fetching_seen import CALENDAR, OF_POLAND, calendar, line, other, sdds

PROVES = [
    "ingestion/to_landing/patterns/seen.py",
    "ingestion/to_landing/patterns/bulk_file.py",
    "ingestion/to_landing/zus_psz/__init__.py",
    "ingestion/to_landing/sdds_calendar/__init__.py",
]


def main() -> int:
    """All scenarios of FETCH-029."""
    cases = Cases()
    cases.same(
        "S-FETCH-029-4",
        "first run of the calendar",
        found=lambda: line(*sdds([OF_POLAND], first=True)).split(":")[1].strip(),
        expected="first run, nothing found",
    )
    cases.same("S-FETCH-029-5", CALENDAR, found=calendar, expected="calendar_2026")
    cases.same("S-FETCH-029-5", OF_POLAND, found=other, expected="not a calendar, listed as a name it saw")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
