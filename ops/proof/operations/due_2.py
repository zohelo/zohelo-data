"""Scenario check of OPER-055: the line "when" in a steps.yaml starts a step.

Written by the architect before the code. ops/runs/due.py and the files of publishers on hold are described in
.assembly/agreed/ops/runs/due.py. The steps (OPER-003) and the records (OPER-004) are stand-ins here. ops.yml and
deploy-portal.yml are prepared and are not changed here: a job of its own starts `python -m ops.runs.due` every hour,
and one after a deploy starts it with "after a deploy", as soon as the file exists.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_due import Platform

PROVES = [
    "ops/runs/due.py",
    "ingestion/common/scheduler.py",
    ".github/workflows/ops.yml",
    ".github/workflows/deploy-portal.yml",
]


def main() -> int:
    """All scenarios of OPER-055."""
    cases = Cases()
    lock = {"storage.lock_check": "daily"}
    cases.same(
        "S-OPER-055-1",
        "the other times on a Monday",
        found=lambda: ", ".join(
            Platform(h="hourly", w="weekly", m="monthly", d="after a deploy", p="a pull request")
            .ran("m", "2026-12-01T05:20:00Z")
            .look("28 04:20", "28 05:20", "28 05:50", "28 06:20")
            .started
        ),
        expected="h 04:20, h 05:20, w 05:20, h 06:20",
    )
    cases.same(
        "S-OPER-055-1",
        "after a load",
        found=lambda: ", ".join(
            Platform(x="after a load")
            .ran("bronze.load", "2026-12-28T08:00:00Z", "nbp")
            .look("28 08:20", "28 09:20")
            .ran("bronze.load", "2026-12-28T09:40:00Z", "gus", "failed")
            .look("28 10:20")
            .ran("bronze.load", "2026-12-28T10:40:00Z", "gus")
            .look("28 11:20")
            .started
        ),
        expected="x 08:20, x 11:20",
    )
    cases.same(
        "S-OPER-055-1",
        "after a deploy",
        found=lambda: ", ".join(
            Platform(x="after a deploy", y="daily").look("28 08:20", "28 08:40", when="after a deploy").started
        ),
        expected="x 08:20, x 08:40",
    )
    cases.same(
        "S-OPER-055-2",
        "missed at 05:00, back at 09:00",
        found=lambda: "started " + Platform(**lock).look("28 09:00", "28 10:00").started[0].split()[1],
        expected="started 09:00",
    )
    cases.same(
        "S-OPER-055-2",
        "a weekly step missed on Monday",
        found=lambda: ", ".join(Platform(w="weekly").look("30 09:00", "31 05:20", "2027-01-04 05:20").started),
        expected="w 09:00, w 05:20",
    )
    cases.same(
        "S-OPER-055-3",
        "run on 1 Jan",
        found=lambda: (
            str(
                len(
                    Platform(m="monthly")
                    .ran("m", "2027-01-01T05:20:00Z")
                    .look("2027-01-02 05:20", "2027-01-31 05:20")
                    .started
                )
            )
            + " starts on 2 Jan"
        ),
        expected="0 starts on 2 Jan",
    )
    cases.same(
        "S-OPER-055-3",
        "the next month",
        found=lambda: Platform(m="monthly").ran("m", "2027-01-01T05:20:00Z").look("2027-02-01 05:20").count(),
        expected="started 1 time",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
