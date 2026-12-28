"""Scenario check of OPER-057: a run stopped by a person is not a failure.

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
from ops.proof.worlds.operations_retry import FAILED, asked, caught_up, from_store, record, state

PROVES = ["ingestion/common/scheduler.py", "ops/runs/health.py"]


def main() -> int:
    """All scenarios of OPER-057."""
    cases = Cases()
    for ends, words in (
        (("system",), "started again, tries used: 1 of 2"),
        (("queue",), "started again, tries used: 1 of 2"),
        (("system", "system"), "not started"),
        (("failure", "failure"), "not started"),
    ):
        cases.same("S-OPER-057-2", " and ".join(ends), found=lambda ends=ends: caught_up(*ends), expected=words)
    cases.same("S-OPER-057-2", "who stopped it", found=lambda: asked("system"), expected="False, False")
    cases.same(
        "S-OPER-057-2", "GitHub does not say", found=lambda: asked("person", refused=403), expected="False, False"
    )
    cases.same("S-OPER-057-2", "in the file", found=lambda: from_store("system"), expected="failed")
    step = [record(2, "landing.extract", "good", 20)]
    parts = [record(2, "landing.extract", "good", 20), record(3, "bronze.load", "good", 21)]
    full = [record(4, "landing.extract", "good", 28), record(4, "bronze.load", "good", 28)]
    for kept in (False, True):
        words = ", each known from the file before" if kept else ""
        cases.same(
            "S-OPER-057-2",
            f"good step{words}",
            found=lambda k=kept: state(FAILED, step, kept=k),
            expected='state "failed"',
        )
        cases.same(
            "S-OPER-057-2",
            f"full run good 2026-12-28{words}",
            found=lambda k=kept: state(FAILED, step, full, kept=k),
            expected='state "good", since 2026-12-28',
        )
    cases.same(
        "S-OPER-057-2", "both steps good in two runs", found=lambda: state(FAILED, parts), expected='state "failed"'
    )
    stopped = [record(4, "landing.extract", "good", 28), record(4, "bronze.load", "stopped by a person", 28)]
    cases.same("S-OPER-057-2", "a person stopped it", found=lambda: state(FAILED, stopped), expected='state "failed"')
    cases.same(
        "S-OPER-057-2",
        "a person stopped a run of a good source",
        found=lambda: state(full, [record(5, "bronze.load", "stopped by a person", 28, 13)]),
        expected='state "good", since 2026-12-28',
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
