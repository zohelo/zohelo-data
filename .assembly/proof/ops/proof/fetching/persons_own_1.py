"""Scenario check of FETCH-023: put_new, senat and nfz_contracts ask the settings about persons before they store.

Written by the architect before the code. ingestion/to_landing/patterns/persons.py (FETCH-021) is a stand-in with the
agreed name `ready`. The publishers are stand-ins, the store is one of the check. What it relies on:

    put_new           (client, bucket, key, body, content_type, asked=False) of ingestion/common/landing_write.py takes
                      the source from the key, which is the part before "/snapshot/" (`01_landing/<source>/snapshot/`,
                      also under another root), the extension from its end and the name of the file from the folder
                      after "/data/". It stores what `ready` gives. A receipt (.receipt.json) is not asked about, nor
                      is a file whose program asked already and says so with asked=True. The names stay as they are
                      because other programs call them
    senat.land        asks for the page with ".html" before anything else, so that receipt and comparison describe what
                      is stored
    nfz_contracts     read_entity asks for every answer of the API with ".json", because the settings cannot look into a
                      ZIP file; the ZIP file and its receipt are made of what may be stored
    not stored        the error of `ready` goes out of put_new as it is
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.fetching_persons_own_1 import FIELD, LOST, written

PROVES = [
    "ingestion/common/landing_write.py",
    "ingestion/to_landing/nfz_contracts/extract.py",
    "ingestion/to_landing/senat/__init__.py",
]


def main() -> int:
    """All scenarios of FETCH-023."""
    cases = Cases()
    one = "S-FETCH-023-1"
    two = "S-FETCH-023-2"
    three = "S-FETCH-023-3"
    entry = b"{" + FIELD + b'"town": "P"}'
    without = b'{"town": "P"}'
    cases.same(one, "put_new", found=lambda: written("sample", entry), expected=without.decode())
    cases.same(
        one,
        "put_new under another root",
        found=lambda: written("sample", entry, root="zz_dev_x/landing"),
        expected=without.decode(),
    )
    cases.same(
        two,
        "field missing",
        found=lambda: written("sample", without),
        expected="not stored: fields to remove not found",
    )
    cases.same(two, "a ZIP file", found=lambda: written("sample", b"PK", "zip"), expected=LOST)
    cases.same(three, "pse_reports", found=lambda: written("pse_reports", entry), expected="0 differences")
    cases.same(three, "a receipt", found=lambda: written("sample", without, "receipt.json"), expected="0 differences")
    cases.same(
        three,
        "its program asked already",
        found=lambda: written("sample", without, asked=True),
        expected="0 differences",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
