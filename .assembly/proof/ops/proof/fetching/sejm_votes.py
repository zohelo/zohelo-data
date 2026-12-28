"""Scenario check of FETCH-020: the votes of each member of the Sejm are fetched.

Written by the architect before the code. It runs the step landing.extract of sejm against a stand-in for the server
(ops/proof/sejm.py) and a store of the check; the state file is that of patterns/progress.py (FETCH-010). What it relies
on:

    one file for each vote   term<t>_member_votes_<sitting>_<number>, from /sejm/term<t>/votings/<sitting>/<number>, the
                      answer as it was sent. The settings about persons do not hold for it ("persons_files")
    which votes       those in the stored answers term<t>_votings_<sitting>. A stored vote is never asked for again
    the order         term 10 before term 9, the newest sitting first, in a sitting by number
    one run           takes at most 800 new votes and prints "sejm: 800 of 10,000 parts stored" (progress.end); the
                      state file holds {"stored": 800, "of": 10000}. The name of a part is that of its file
    the start         one listing of the stored files of the source tells which votes are there. A listing for each vote
                      would be 15,000 requests in every run
    a vote that fails  the run ends as failed; the next one asks for it and for no vote that is stored
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.fetching_sejm_votes import on_list, one_fails, order, sitting

PROVES = ["ingestion/to_landing/sejm/__init__.py", "ingestion/to_landing/sejm/member_votes.py"]


def main() -> int:
    """All scenarios of FETCH-020."""
    cases = Cases()
    one = "S-FETCH-020-1"
    three = "S-FETCH-020-3"
    cases.same(one, "60 votes", found=sitting, expected="60 files with receipt")
    cases.same(one, "the order", found=order, expected="10/11/1 10/11/2 10/2/1 10/2/2 9/80/1")
    cases.same(one, "a vote that fails", found=one_fails, expected="failed, then 0 asked again, 3 stored")

    cases.same(three, "list vote", found=on_list, expected="stored")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
