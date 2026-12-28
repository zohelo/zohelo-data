"""Scenario check of OPER-070: the days from the release of the publisher to our published value.

Written by the architect before the code. What the coder has to know:

    ops/runs/delay.py
    PROMISE = 95, DAYS = 8, FILE = "_control/delays.json"
    days(released: str, published: str) -> int      dates as "YYYY-MM-DD".
    month(releases: list[dict], not_measured: int, today: str) -> dict
        releases: {"kpi", "released", "file", "published"}, file and published "" while there is none. Gives {"percent",
        "late", "not_measured"}. A release that is not published counts as late once it is more than DAYS old on today,
        and is not counted before. A KPI with several releases counts once, with its slowest. percent: whole number,
        rounded down; None when nothing is counted. late: [{"kpi", "days", "step"}], the slowest first, then by name;
        days up to today when nothing is published. step is where most of the time went: "landing.extract" from the
        release to the file (also when there is no file, and when both took the same time), "gold.publish" from the file
        to the publishing.
    text(result: dict) -> list[str]
        "94 percent, promise 95", then one line "<kpi>: 11 days, gold.publish" for every late one, then
        "30 not measured"; the first line is "nothing released, promise 95" when percent is None.
    main(today: str = "")  today is the present day in UTC when it is not given. FILE in the bucket
        STORAGE_LAKEHOUSE_BUCKET_NAME keeps the releases of the last 400 days as the list above. The step
        adds every entry of ops.runs.releases.read() with a planned day up to today (one release is one kpi with one
        planned day; released is planned, file is real), fills file when it comes later, and fills published with the
        day of the end of the first good record (result "good") of the step gold.publish that ends on the day of the
        file or later: ops.runs.record.records(<oldest day it needs>). The entries of read() with the state "no date
        announced" are the ones not measured. It prints text() for the releases of the present month, and in the
        first 8 days of a month before it the text of the month before; the month is that of the day released.
    steps.yaml  runs.delay: {run: "ops.runs.delay:main", after: runs.releases}
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.step_line import step_line
from ops.proof.worlds.operations_delay import step

PROVES = ["ops/runs/delay.py", "ops/runs/steps.yaml"]


def main() -> int:
    """All scenarios of OPER-070."""
    cases = Cases()
    cases.same(
        "S-OPER-070-1",
        "the step keeps every release with its file and the first good publishing after it",
        found=lambda: step()[0],
        expected=[
            "a 2026-12-21 2026-12-22 2026-12-25",
            "b 2026-12-15  ",
            "e 2026-11-28 2026-12-24 2026-12-25",
            "g 2026-12-01 2026-12-02 2026-12-04",
        ],
    )
    cases.same(
        "S-OPER-070-1",
        "it runs after the calendar",
        found=lambda: step_line("ops/runs/steps.yaml", "runs.delay"),
        expected="ops.runs.delay:main, after: runs.releases",
    )
    cases.same(
        "S-OPER-070-2",
        "the step prints the month",
        found=lambda: step()[1],
        expected=["66 percent, promise 95", "b: 12 days, landing.extract", "1 not measured"],
    )
    cases.same(
        "S-OPER-070-2",
        "when the month has ended, it stands there once more",
        found=lambda: step("2027-01-02")[1],
        expected=[
            "66 percent, promise 95",
            "b: 18 days, landing.extract",
            "1 not measured",
            "nothing released, promise 95",
            "1 not measured",
        ],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
