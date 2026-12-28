"""Scenario check of FETCH-030: a long first load says how far it is and goes on where it stopped.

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
from ops.proof.worlds.fetching_progress import bdl, dbw

PROVES = [
    "ingestion/to_landing/patterns/progress.py",
    "ingestion/to_landing/gus_bdl/__init__.py",
    "ingestion/to_landing/gus_dbw/extract.py",
]


def main() -> int:
    """All scenarios of FETCH-030."""
    cases = Cases()
    try:
        bdl()
    except (Exception, SystemExit) as fault:
        keys = ("stored", "planned", "stopped", "other job", "done")
        dict.fromkeys(keys, f"{type(fault).__name__}: {fault}")
    dbw_90 = '"parts":{"stored":90,"of":120}'
    cases.same("S-FETCH-030-1", "gus_dbw, 90 of 120 indicators stored", found=lambda: dbw(89)[0][:-8], expected=dbw_90)
    cases.same(
        "S-FETCH-030-1", "gus_dbw with --filter", found=lambda: dbw(119, words="120")[0][:13], expected="no state file"
    )
    cases.same("S-FETCH-030-1", "gus_dbw, job 1", found=lambda: dbw(119, shard="1/3")[0][:13], expected="no state file")
    one = ["gus_dbw: 31 planned", "asked for 1"]
    cases.same("S-FETCH-030-2", "gus_dbw, 89 stored", found=lambda: dbw(89)[1], expected=one)
    failed = "failed: no part stored in this run"
    cases.same(
        "S-FETCH-030-3",
        "gus_dbw, 90 before, 90 after",
        found=lambda: (dbw(90, gives=0)[0], failed in dbw(90, gives=0)[1]),
        expected=(f"{dbw_90}, code 1", True),
    )
    cases.same(
        "S-FETCH-030-3",
        "gus_dbw, the last two files answer 404",
        found=lambda: dbw(118, missing=2)[0],
        expected='"parts":{"stored":118,"of":118}, code 0',
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
