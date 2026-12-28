"""Scenario check of OPER-015: the line "when" in a steps.yaml starts a step.

Written by the architect before the code. ops/runs/due.py and the files of publishers on hold are described in
.assembly/agreed/ops/runs/due.py. The steps (OPER-003) and the records (OPER-004) are stand-ins here. ops.yml and
deploy-portal.yml are prepared and are not changed here: a job of its own starts `python -m ops.runs.due` every hour,
and one after a deploy starts it with "after a deploy", as soon as the file exists.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_due import HOURS, Platform, ended_badly, recorded

PROVES = [
    "ops/runs/due.py",
    "ingestion/common/scheduler.py",
    ".github/workflows/ops.yml",
    ".github/workflows/deploy-portal.yml",
]


def main() -> int:
    """All scenarios of OPER-015."""
    cases = Cases()
    lock = {"storage.lock_check": "daily"}
    cases.same(
        "S-OPER-015-1",
        "daily, last run yesterday",
        found=lambda: Platform(**lock).ran("storage.lock_check", "2026-12-27T05:20:00Z").look(*HOURS).count(),
        expected="started 1 time",
    )
    cases.same("S-OPER-015-1", "its record", found=recorded, expected="platform storage.lock_check good")
    cases.same(
        "S-OPER-015-1",
        "a bad end",
        found=ended_badly,
        expected="a 05:20, b 05:20, c 05:20; a failed, b failed, c good; ends [1, 0]",
    )
    cases.same(
        "S-OPER-015-1",
        "a time that nobody knows",
        found=lambda: (lambda p: f"{p.started} ends {p.codes}")(Platform(x="fortnightly", y="daily").look("28 08:20")),
        expected="['y 08:20'] ends [1]",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
