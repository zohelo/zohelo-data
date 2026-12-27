"""Starts the steps whose time has come (OPER-015): the line "when" of a steps.yaml. Times are UTC.

ops.yml runs `python -m ops.runs.due` every hour, deploy-portal.yml `python -m ops.runs.due "after a deploy"` after a
deploy (OPER-016). A step with one of these times has one start in its span, from 05:00 of its first day on; one that
was missed starts later in the span. Every start leaves a record (ops/runs/record.py) with the source "platform", and
any record in the span counts, also a failed one.

A publisher on hold is a file HOLDS<publisher>.json: {"publisher": "GUS", "since": "2026-12-27", "sources": ["gus_bdl"]}
(written by ingestion/to_landing/patterns/hold.py, FETCH-006). Its sources are not started: the summary of the scheduler
names them in "on_hold" as {"source", "run", "reason": "publisher on hold"}, which is no failure.
"""

WHEN = ("hourly", "daily", "weekly", "monthly", "after a load", "after a deploy", "a pull request")
HOLDS = "_control/state/holds/"


def main(when: str = "", now: str = "") -> int:
    """Without `when` every step that is due: hourly, daily, weekly (Monday), monthly (day 1), and "after a load" when a
    bronze.load ended well since its last start. With `when` every step with exactly this line. A step that ends badly
    does not stop the next; the answer is 1 when one did or has another "when". now: "2026-12-27T09:00Z", else the
    clock. Steps with "a pull request" are never started here."""


def on_hold() -> dict[str, str]:
    """Each source on hold and its publisher."""
