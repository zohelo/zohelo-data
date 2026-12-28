"""Scenario check of OPER-019: the days from the release of the publisher to our published value.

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
from ops.proof.worlds.operations_delay import december, delay, late, named, release

PROVES = ["ops/runs/delay.py", "ops/runs/steps.yaml"]


def main() -> int:
    """All scenarios of OPER-019."""
    cases = Cases()
    cases.same(
        "S-OPER-019-1",
        "21 and 25 December",
        found=lambda: f"{delay().days('2026-12-21', '2026-12-25')} days",
        expected="4 days",
    )
    cases.same("S-OPER-019-2", "188 of 200", found=named, expected='"94 percent, promise 95", 12 names')
    cases.same(
        "S-OPER-019-2",
        "the late ones with their step, the slowest first",
        found=lambda: december()[1:7],
        expected=[*(f"build_{n}: 11 days, gold.publish" for n in range(5)), "file_0: 10 days, landing.extract"],
    )
    cases.same(
        "S-OPER-019-2",
        "8 days are in time, 9 are late; rounded down; the slowest release counts",
        found=lambda: late(
            release("a", "2026-12-01", "2026-12-01", "2026-12-09"),
            release("b", "2026-12-01", "2026-12-01", "2026-12-02"),
            release("b", "2026-12-10", "2026-12-10", "2026-12-19"),
            release("c", "2026-12-01", "2026-12-01", "2026-12-01"),
        ),
        expected=(66, [("b", 9, "gold.publish")]),
    )
    cases.same(
        "S-OPER-019-2",
        "not published: late after 8 days, before that not counted",
        found=lambda: late(release("a", "2026-12-22"), release("b", "2026-12-23")),
        expected=(0, [("a", 9, "landing.extract")]),
    )
    cases.same(
        "S-OPER-019-3",
        "30 without a date",
        found=lambda: f'"{delay().text(delay().month([], 30, "2026-12-31"))[-1]}"',
        expected='"30 not measured"',
    )
    cases.same(
        "S-OPER-019-3",
        "they do not change the percentage",
        found=lambda: delay().month([release("a", "2026-12-01", "2026-12-01", "2026-12-02")], 30, "2026-12-31"),
        expected={"percent": 100, "late": [], "not_measured": 30},
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
