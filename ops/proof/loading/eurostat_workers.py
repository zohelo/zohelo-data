"""Scenario check of LOAD-005: the large Eurostat load uses the same workers.

Written by the architect before the code. It starts the load with ops/proof/entity_load.py, which stands in for
ingestion/common/workers.py with its agreed names. What it relies on is the same as for the loads of GUS:

    a dataset with "worker stopped twice (signal ...)"   goes to the list of refused files with that reason
    another error of the work                            stays failed, and the next run takes the dataset again
    an item given to run()                               is a name, not a dict; run() may be called in portions
    datasets above BIG_BYTES                             are still loaded alone, with workers=1
    left                                                 is "remaining" in the summary as today; the run also
                                                         prints "313 left", and the load ends with 2
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.entity_load import load

PROVES = ["ingestion/to_bronze/eurostat/entities.py"]
DIFFICULT = ["DEMO_R_MLIFE", "EF_MP_TENURE"]
ORDINARY = [f"NAMA_{n}" for n in range(1, 9)]


def ten(killed: set[str]) -> str:
    """2 difficult and 8 ordinary datasets; these stop their workers twice."""
    found = load("eurostat", [*DIFFICULT, *ORDINARY], killed=killed)
    good, refused = found.committed, found.refused
    if good & set(refused) or not all("worker stopped twice" in why for why in refused.values()):
        return f"loaded {sorted(good)}, refused {refused}"
    if set(refused) != killed:
        return f"refused {refused}"
    decided = len(good | set(refused))
    return f"{decided} decided, {10 - decided} without a result"


def failed() -> str:
    """The storage did not answer for one dataset: it is not refused for good."""
    found = load("eurostat", ORDINARY, broken={"NAMA_3": "no answer from the storage"})
    return f"{len(found.committed)} loaded, {len(found.refused)} refused, ended with {found.code}"


def out_of_time() -> str:
    """The time is over after 500 of 813 datasets."""
    found = load("eurostat", [f"D{n}" for n in range(813)], most=500)
    if len(found.committed) != 500 or found.refused or found.code != 2:
        return f"{len(found.committed)} loaded, {len(found.refused)} refused, ended with {found.code}"
    said = "313 left" in found.printed
    return f"{found.summary['remaining']} left" if said else "it does not say how many are left"


def large() -> str:
    """One dataset is larger than BIG_BYTES."""
    found = load("eurostat", ORDINARY, big={"NAMA_5"})
    return f"{len(found.committed)} loaded, alone: {', '.join(sorted(found.alone))}"


def all_done() -> str:
    """Nothing is left."""
    found = load("eurostat", ORDINARY)
    return f"{len(found.committed)} loaded, {found.summary['remaining']} remaining, ended with {found.code}"


def main() -> int:
    """All scenarios of LOAD-005."""
    cases = Cases()
    cases.same(
        "S-LOAD-005-1",
        "2 difficult and 8 ordinary datasets",
        found=lambda: ten(set(DIFFICULT)),
        expected="10 decided, 0 without a result",
    )
    cases.same(
        "S-LOAD-005-1",
        "only one of them stops its worker",
        found=lambda: ten({"EF_MP_TENURE"}),
        expected="10 decided, 0 without a result",
    )
    cases.same("S-LOAD-005-1", "an error of the storage", found=failed, expected="7 loaded, 0 refused, ended with 1")
    cases.same("S-LOAD-005-1", "a large dataset", found=large, expected="8 loaded, alone: NAMA_5")
    cases.same("S-LOAD-005-2", "500 of 813 done", found=out_of_time, expected="313 left")
    cases.same("S-LOAD-005-2", "all done", found=all_done, expected="8 loaded, 0 remaining, ended with 0")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
