"""Scenario check of FETCH-045: no file with private persons is stored unreduced.

Written by the architect before the code. It fetches made-up files from a stand-in for the publisher into a store of the
check. ops/access/persons.py (ACCESS-003) is a stand-in with the agreed names. What it relies on:

    ingestion/to_landing/patterns/persons.py   ready, other_ways and check_pull_request, agreed in .assembly/agreed/
    ingestion/to_landing/patterns/bulk_file.py   main(source, "load", specs=...) asks `ready` for each file, with the
                      extension of the address when the format is "raw" (".csv"), else that of the format (".json").
                      It asks before `reduce:` of the file declaration, so that the settings see the file as published.
                      The receipt describes the bytes that are stored, and a file that gives the same bytes again is
                      not stored again
    not stored        the run fails; its words (printed or in the error) hold "not stored: fields to remove not found"
    which files       a source of ops/access/persons.yaml may have "persons_files": patterns for the names of its files
                      with persons ("term*_members"). Its other files are stored as they are. Without the line all are
    another way       a program in ingestion/to_landing/<source>/ of a source with rules that calls put_object,
                      upload_file, put_new or put_landed and never calls persons.ready
    the printed list  check_pull_request prints "<names> listed", the names joined by ", "; nothing when there is none
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.persons import LOST
from ops.proof.worlds.fetching_persons import PEOPLE, absent, own_rule_after, refused, unchanged

PROVES = ["ingestion/to_landing/patterns/bulk_file.py", "ingestion/to_landing/patterns/persons.py"]


def main() -> int:
    """All scenarios of FETCH-045."""
    cases = Cases()
    one = "S-FETCH-045-1"
    two = "S-FETCH-045-2"
    cases.same(one, "100 rows", found=absent, expected="stored, fields absent")
    cases.same(one, "100 entries of JSON", found=lambda: absent(ending="json"), expected="stored, fields absent")
    cases.same(one, "the same file again", found=lambda: absent(times=2), expected="stored, fields absent")
    cases.same(one, "a rule of its own after it", found=own_rule_after, expected="asked 1 time, ['town']")
    cases.same(one, "a source without rules", found=lambda: unchanged("other", "people"), expected="as published")
    cases.same(
        one, "a file without persons", found=lambda: unchanged("parted", "term10_prints"), expected="as published"
    )
    cases.same(
        one,
        "the file with persons beside it",
        found=lambda: absent(source="parted", entity="term10_members"),
        expected="stored, fields absent",
    )
    renamed = [{("nazwisko" if key == "name" else key): value for key, value in row.items()} for row in PEOPLE]
    cases.same(
        two,
        'column "nazwisko" is gone',
        found=lambda: refused(renamed),
        expected="not stored: fields to remove not found",
    )
    cases.same(two, "a web page", found=lambda: refused(renamed[:1], ending="html"), expected=LOST)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
