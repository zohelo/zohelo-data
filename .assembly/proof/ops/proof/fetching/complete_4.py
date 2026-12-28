"""Scenario check of FETCH-034: a first load is complete only when nothing is missing.

Written by the architect before the code. complete.py has the names agreed in .assembly/agreed/ and uses the state file
of progress.py (FETCH-010). GUS BDL is started on a temporary object store (ops/proof/bdl_load.py). What it relies on:

    the check            is landing.verify of gus_bdl. The listed groups are those of Bdl.shared().subgroups(), the
                         stored ones those of inspect.landing_versions, today the date of today in Warsaw. A source that
                         is not complete is no failure: the result of verify stays what it is today
    the list of names    "missing" in _control/state/parts_gus_bdl.json
    landing.extract      with "initial" or "refresh" in the filter: complete.next_run decides which of the two it is,
                         and the run prints `gus_bdl: run "first load"` or `gus_bdl: run "refresh"`. The names after
                         "initial" only give the order of the first load
    a refresh            is done by job 0; the other jobs of that run end at once with 0
    landing.inspect      goes on to do nothing for "initial" and now also for "refresh"
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.fetching_complete import whole

PROVES = [
    "ingestion/to_landing/patterns/complete.py",
    "ingestion/to_landing/gus_bdl/__init__.py",
    "ingestion/to_landing/gus_bdl/verify.py",
    "ingestion/to_landing/gus_bdl/inspect.py",
]


def main() -> int:
    """All scenarios of FETCH-034."""
    cases = Cases()
    keys = ("missing", "names", "goes on", "not yet", "all", "next", "other job", "day", "new group")
    try:
        found = whole()
    except (Exception, SystemExit) as fault:
        found = dict.fromkeys(keys, f"{type(fault).__name__}: {str(fault)[:200]}")
    cases.same("S-FETCH-034-2", "the run after it", found=found["next"], expected='run "refresh"')
    cases.same("S-FETCH-034-2", "another job of the refresh", found=found["other job"], expected="[] 0")
    cases.same("S-FETCH-034-2", "the first day stays", found=found["day"], expected="2027-01-03")
    cases.same("S-FETCH-034-3", "156 missing", found=found["goes on"], expected='run "first load"')
    cases.same("S-FETCH-034-3", "the word refresh too early", found=found["not yet"], expected='run "first load"')
    again = 'not complete, 1 names, run "first load"'
    cases.same("S-FETCH-034-3", "a new group is listed", found=found["new group"], expected=again)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
