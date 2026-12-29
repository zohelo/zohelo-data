"""Scenario check of FETCH-021: no file with private persons is stored unreduced.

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
from ops.proof.worlds.fetching_persons import PEOPLE, ways

PROVES = ["ingestion/to_landing/patterns/bulk_file.py", "ingestion/to_landing/patterns/persons.py"]


def main() -> int:
    """All scenarios of FETCH-021."""
    cases = Cases()
    three = "S-FETCH-021-3"
    [{("nazwisko" if key == "name" else key): value for key, value in row.items()} for row in PEOPLE]
    today = "ceidg, ms_krs, nfz_contracts, senat listed"
    cases.same(three, "today", found=ways, expected=today)
    asks = "def land(client, bucket, key, body, kind):\n    body = persons.ready('senat', body, '.html')\n"
    asks += "    client.put_object(Bucket=bucket, Key=key, Body=body)\n"
    cases.same(
        three,
        "senat asks the settings",
        found=lambda: ways({"senat/__init__.py": asks}),
        expected="ceidg, ms_krs, nfz_contracts listed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
