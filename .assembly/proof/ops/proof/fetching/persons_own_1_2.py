"""Scenario check of FETCH-046: put_new, senat and nfz_contracts ask the settings about persons before they store.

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
from ops.proof.worlds.fetching_persons_own_1 import nfz

PROVES = [
    "ingestion/common/landing_write.py",
    "ingestion/to_landing/nfz_contracts/extract.py",
    "ingestion/to_landing/senat/__init__.py",
]


def main() -> int:
    """All scenarios of FETCH-046."""
    cases = Cases()
    one = "S-FETCH-046-1"
    cases.same(one, "nfz_contracts", found=nfz, expected="2 pages, field absent")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
