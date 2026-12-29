"""Scenario check of OPER-056: the line "when" in a steps.yaml starts a step.

Written by the architect before the code. ops/runs/due.py and the files of publishers on hold are described in
.assembly/agreed/ops/runs/due.py. The steps (OPER-003) and the records (OPER-004) are stand-ins here. ops.yml and
deploy-portal.yml are prepared and are not changed here: a job of its own starts `python -m ops.runs.due` every hour,
and one after a deploy starts it with "after a deploy", as soon as the file exists.

The scheduler runs on a machine with only requests and yaml, so holds.py imports ingestion.common.r2 inside its
function. When the storage cannot be read, nothing is on hold and annotate("warning", ...) of ingestion/common/report.py
says so; the loads still start.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_due import late_catch_up, on_hold

PROVES = [
    "ops/runs/holds.py",
    "ops/runs/due.py",
    "ingestion/common/scheduler.py",
    ".github/workflows/ops.yml",
    ".github/workflows/deploy-portal.yml",
]


def main() -> int:
    """All scenarios of OPER-056."""
    cases = Cases()
    cases.same(
        "S-OPER-056-4",
        "on hold: 4 sources",
        found=lambda: on_hold("a", "b", "c", "d"),
        expected='0 starts, "publisher on hold"; 1 of 5, 0',
    )
    cases.same("S-OPER-056-4", "nothing on hold", found=on_hold, expected="5 starts, none on hold; 5 of 5, 0")
    cases.same("S-OPER-056-4", "an older time of the source", found=late_catch_up, expected="0 starts")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
