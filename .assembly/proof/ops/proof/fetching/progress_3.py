"""Scenario check of FETCH-031: a long first load says how far it is and goes on where it stopped.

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
    imports                 of the parts of gus_bdl, of ingestion/common/r2.py and of botocore stand inside the
                            functions, because the scheduler loads this file on a machine without these packages
    a run without progress  ends with 1, also when no step of it had an error
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.fetching_progress import bdl

PROVES = [
    "ingestion/to_landing/patterns/progress.py",
    "ingestion/to_landing/gus_bdl/__init__.py",
    "ingestion/to_landing/gus_dbw/extract.py",
]


def main() -> int:
    """All scenarios of FETCH-031."""
    cases = Cases()
    try:
        found = bdl()
    except (Exception, SystemExit) as fault:
        keys = ("stored", "planned", "stopped", "other job", "done")
        found = dict.fromkeys(keys, f"{type(fault).__name__}: {fault}")
    cases.same(
        "S-FETCH-031-1", "gus_bdl, 400 stored", found=found["stored"], expected='"parts":{"stored":400,"of":2423}'
    )
    cases.same("S-FETCH-031-2", "400 stored", found=found["planned"], expected="2,023 planned")
    cases.same("S-FETCH-031-2", "another job", found=found["other job"], expected="ended with 0, planned False")
    failed = "failed: no part stored in this run"
    cases.same("S-FETCH-031-3", "400 before, 400 after", found=found["stopped"], expected=failed)
    cases.same("S-FETCH-031-3", "nothing missing", found=found["done"], expected='0 0 "parts":{"stored":401,"of":401}')
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
