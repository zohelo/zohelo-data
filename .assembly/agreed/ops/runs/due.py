"""Starts the steps whose time has come (OPER-015): the line "when" of a steps.yaml. Times are UTC.

ops.yml runs `python -m ops.runs.due` every hour, deploy-portal.yml `python -m ops.runs.due "after a deploy"` after a
deploy (OPER-016). A step with one of these times has one start in its span, from 05:00 of its first day on; one that
was missed starts later in the span. Every start leaves a record (ops/runs/record.py) with the source "platform", and
any record in the span counts, also a failed one.
"""

WHEN = ("hourly", "daily", "weekly", "monthly", "after a load", "after a deploy", "a pull request")


def main(when: str = "", now: str = "") -> int:
    """Without `when` every step that is due: hourly, daily, weekly (Monday), monthly (day 1), and "after a load" when a
    bronze.load ended well since its last start. With `when` every step with exactly this line. A step that ends badly
    does not stop the next; the answer is 1 when one did or has another "when". now: "2026-12-27T09:00Z", else the
    clock. Steps with "a pull request" are never started here."""
