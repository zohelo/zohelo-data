"""Scenario check of FETCH-048: ceidg and ms_krs use the settings about persons, and no other way of writing is left.

Written by the architect before the code. ops/access/persons.py (ACCESS-003) is a stand-in with the agreed names and the
settings of ops/access/persons.yaml. The answers are made up in the shape of the published ones; no person is real. What
it relies on:

    ceidg.fetch       asks for every answer with ".json" and the name "counts" and goes on with what comes back: the
                      whole entry about a firm ("firmy") is gone, the count stays. The document that is stored has the
                      fields of today and its own file is not asked about again
    Api.extract       of ms_krs asks for every answer with ".json" and the name of the part (extracts_01). The settings
                      drop section 2 (board, partners, proxies). What is stored has the fields of today: the settings
                      may leave more than the program needs, and then the program still takes only what it needs
    not stored        an answer in which the settings do not find their fields ends the run with the words
                      "not stored: fields to remove not found"; nothing of it is stored
    the check         persons.check_pull_request(root) gives one text for each source that writes by another way, with
                      its name in it; other_ways (FETCH-021) finds them. "listed" counts them
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.persons import LOST
from ops.proof.worlds.fetching_persons_own_2 import company, court, lost, more_removed, without

PROVES = [
    "ingestion/to_landing/ceidg/extract.py",
    "ingestion/to_landing/ms_krs/extract.py",
    "ingestion/to_landing/patterns/persons.py",
]


def main() -> int:
    """All scenarios of FETCH-048."""
    cases = Cases()
    one = "S-FETCH-048-1"
    cases.same(one, "a sample of ms_krs", found=company, expected="0 fields more than before")
    cases.same(one, "the settings remove more", found=more_removed, expected="PRÓBA S.A., legal form None")
    cases.same(one, "ms_krs without section 2", found=lambda: lost(lambda: court(without("dzialX"))), expected=LOST)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
