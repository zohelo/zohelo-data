"""Starts the steps whose time has come (OPER-015): the line "when" of a steps.yaml. Times are UTC.

ops.yml runs `python -m ops.runs.due` every hour, deploy-portal.yml `python -m ops.runs.due "after a deploy"` after a
deploy (OPER-016). A step with a span time (hourly, daily, weekly, monthly) has one start in its span, from 05:00 of its
first day on; one that was missed starts later in the span. A step "after a load" starts once for each load that ended
well after its last record. A step "after a deploy" starts each time the deploy calls it. Every start leaves a record
(ops/runs/record.py) with the source "platform", and any record in the span counts, also a failed one.
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
import os
import sys

from ops import steps
from ops.runs import record

WHEN = ("hourly", "daily", "weekly", "monthly", "after a load", "after a deploy", "a pull request")
PERIODS = ("hourly", "daily", "weekly", "monthly")  # the times with a span; "a pull request" belongs to another check
LOAD = "bronze.load"  # the record of a load; "after a load" waits for one that ended well
FIRST_HOUR = 5  # a daily, weekly or monthly span begins at this hour (UTC)
STAMP = "%Y-%m-%dT%H:%MZ"


def main(when: str = "", now: str = "") -> int:
    """Starts every step whose time has come, or only the steps with `when`; answers 1 when one ended badly or has a
    time that is not known, else 0."""
    moment = _moment(now)
    chosen = [step for step in steps.steps().values() if step.when and (not when or step.when == when)]
    answers = [_handle(step, moment, when) for step in chosen]
    return 1 if any(answers) else 0


def _moment(now: str) -> datetime:
    """The moment of the run: the text given, such as "2026-12-27T09:00Z", else the clock."""
    if not now:
        return datetime.now(UTC).replace(second=0, microsecond=0)
    return datetime.strptime(now, STAMP).replace(tzinfo=UTC)


def _handle(step: steps.Step, moment: datetime, when: str) -> int:
    """Starts the step when its time has come; answers 1 for a time nobody knows or a start that ended badly."""
    if step.when not in WHEN:
        return 1
    if step.when == "after a deploy":
        return _run(step, moment) if when == step.when else 0
    if step.when == "after a load":
        return _run(step, moment) if _loaded(step.name, moment) else 0
    if step.when not in PERIODS:
        return 0
    span = _span_start(step.when, moment)
    if moment < span or _recorded(step.name, span):
        return 0
    return _run(step, moment)


def _span_start(period: str, moment: datetime) -> datetime:
    """The first moment of the span that holds this moment: the hour, or the day, week or month of this date, from
    FIRST_HOUR of its first day on. Before that moment the span has not begun."""
    if period == "hourly":
        return moment.replace(minute=0)
    if period == "daily":
        first = moment.date()
    elif period == "weekly":
        first = moment.date() - timedelta(days=moment.weekday())
    else:
        first = moment.date().replace(day=1)
    return datetime.combine(first, time(FIRST_HOUR), tzinfo=UTC)


def _recorded(name: str, span: datetime) -> bool:
    """Whether a record of this step begins in the span, a failed one too."""
    since = span.strftime("%Y-%m-%dT%H:%M")
    found = record.records(span.strftime("%Y-%m-%d"))
    return any(item["step"] == name and item["start"][:16] >= since for item in found)


def _loaded(name: str, moment: datetime) -> bool:
    """Whether a load ended well after the last record of this step; the records of yesterday count too."""
    found = record.records((moment - timedelta(days=1)).strftime("%Y-%m-%d"))
    last = max((item["start"][:16] for item in found if item["step"] == name), default="")
    return any(item["step"] == LOAD and item["result"] == "good" and item["start"][:16] > last for item in found)


def _run(step: steps.Step, moment: datetime) -> int:
    """Starts the step and leaves its record; a fault is recorded as a failure. Answers 1 unless it ended well."""
    stamp = moment.strftime(STAMP)
    try:
        code = steps.start(step.name)
    except (ImportError, OSError, ValueError) as fault:
        code, error = 1, f"{type(fault).__name__}: {fault}"
    else:
        error = "" if code == 0 else f"ends {code}"
    status = "success" if code == 0 else "failure"
    record.write(
        record.record(
            run=os.environ.get("GITHUB_RUN_ID", ""),
            source="platform",
            step=step.name,
            start=stamp,
            end=stamp,
            status=status,
            error=error,
        )
    )
    return int(code != 0)


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
