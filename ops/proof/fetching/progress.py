"""Scenario check of FETCH-010: a long first load says how far it is and goes on where it stopped.

Written by the architect before the code. progress.py has the names agreed in .assembly/agreed/. The loads of GUS are
started on a temporary object store (ops/proof/bdl_load.py and ops/proof/files.py). What it relies on besides them:

    "the record"            is the state file _control/state/parts_<source>.json; the records of runs have no field for
                            parts
    gus_bdl                 landing.extract with "initial": the listed groups are those of Bdl.shared().subgroups(),
                            the stored ones those of inspect.landing_versions, both read again after the last step.
                            begin() stands before the first step, end() after the last. Only job 0 does this
    gus_dbw                 a part is an indicator, its name the number. It is stored when all files listed for it are
                            in Landing. An indicator without files, and one of which a file answered 404 in this run,
                            is not counted at all. Only job 0 and only a load without --filter does this
    a run without progress  ends with 1, also when no step of it had an error
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.fetching_progress import bdl, words

PROVES = [
    "ingestion/to_landing/patterns/progress.py",
    "ingestion/to_landing/gus_bdl/__init__.py",
    "ingestion/to_landing/gus_dbw/extract.py",
]


def main() -> int:
    """All scenarios of FETCH-010."""
    cases = Cases()
    try:
        bdl()
    except (Exception, SystemExit) as fault:
        keys = ("stored", "planned", "stopped", "other job", "done")
        dict.fromkeys(keys, f"{type(fault).__name__}: {fault}")
    kept = "{} ['c', 'b'] 0 {'stored': 2, 'of': 3} ['c'] 2027-01-10"
    cases.same("S-FETCH-010-1", "progress.py alone", found=words, expected=kept)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
