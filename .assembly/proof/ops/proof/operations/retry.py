"""Scenario check of OPER-007: a run stopped by a person is not a failure.

Written by the architect before the code. The scheduler is started as run.py does. How GitHub tells the two apart was
read from the runs of this repository on 27 Dec 2026: both have the conclusion "cancelled"; only a job that a person
stopped has the annotation "The run was canceled by @<name>.", the others say "The operation was canceled." (limit of
time) or "Canceling since a higher priority waiting request for <group> exists". Only cancelled runs are asked about.

- Each entry of "caught_up" in the summary of the scheduler gets "tries": "<used> of 2"; a run that a person stopped is
  no try.
- ops/runs/health.py: by_person and the results of a record as .assembly/agreed/ops/runs/health.py says; its main asks
  by_person about every record it reads that says "stopped by the system".
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_retry import asked, caught_up, from_store, record

PROVES = ["ingestion/common/scheduler.py", "ops/runs/health.py"]


def main() -> int:
    """All scenarios of OPER-007."""
    cases = Cases()
    for ends, words in (
        (("person",), "started again, tries used: 0 of 2"),
        (("person", "failure"), "started again, tries used: 1 of 2"),
        (("person", "person", "person"), "started again, tries used: 0 of 2"),
        (("person", "success"), "not started"),
    ):
        cases.same("S-OPER-007-1", " and ".join(ends), found=lambda ends=ends: caught_up(*ends), expected=words)
    cases.same("S-OPER-007-1", "who stopped it", found=lambda: asked("person"), expected="True, True")
    cases.same("S-OPER-007-1", "in the file", found=lambda: from_store("person"), expected="good")
    [record(2, "landing.extract", "good", 20)]
    [record(2, "landing.extract", "good", 20), record(3, "bronze.load", "good", 21)]
    [record(4, "landing.extract", "good", 28), record(4, "bronze.load", "good", 28)]
    [record(4, "landing.extract", "good", 28), record(4, "bronze.load", "stopped by a person", 28)]
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
