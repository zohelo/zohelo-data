"""Starts the steps whose time has come (OPER-015): the line "when" of a steps.yaml. Times are UTC.

ops.yml runs `python -m ops.runs.due` every hour, deploy-portal.yml `python -m ops.runs.due "after a deploy"` after a
deploy (OPER-016). A step with one of these times has one start in its span, from 05:00 of its first day on; one that
was missed starts later in the span. Every start leaves a record (ops/runs/record.py) with the source "platform", and
any record in the span counts, also a failed one.
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
import os

from ops import steps
from ops.runs import record

WHEN = ("hourly", "daily", "weekly", "monthly", "after a load", "after a deploy", "a pull request")
PERIODS = ("hourly", "daily", "weekly", "monthly")  # started here; the other times belong to OPER-055 and OPER-056
FIRST_HOUR = 5  # a daily, weekly or monthly span begins at this hour (UTC)
STAMP = "%Y-%m-%dT%H:%MZ"


def main(when: str = "", now: str = "") -> int:
    """Starts every step whose time has come, or only the steps with `when`; answers 1 when one ended badly or has a
    time that is not known, else 0."""
    moment = _moment(now)
    chosen = [step for step in steps.steps().values() if step.when and (not when or step.when == when)]
    answers = [_handle(step, moment) for step in chosen]
    return 1 if any(answers) else 0


def _moment(now: str) -> datetime:
    """The moment of the run: the text given, such as "2026-12-27T09:00Z", else the clock."""
    if not now:
        return datetime.now(UTC).replace(second=0, microsecond=0)
    return datetime.strptime(now, STAMP).replace(tzinfo=UTC)


def _handle(step: steps.Step, moment: datetime) -> int:
    """Starts the step when its span has no record yet; answers 1 for a time nobody knows or a start that ended
    badly."""
    if step.when not in WHEN:
        return 1
    if step.when not in PERIODS:
        return 0
    if _recorded(step.name, _span_start(step.when, moment)):
        return 0
    return _run(step, moment)


def _span_start(period: str, moment: datetime) -> datetime:
    """The first moment of the span that holds this moment: the hour, or the day, week or month from FIRST_HOUR on."""
    if period == "hourly":
        return moment.replace(minute=0)
    shifted = moment - timedelta(hours=FIRST_HOUR)
    if period == "daily":
        first = shifted.date()
    elif period == "weekly":
        first = shifted.date() - timedelta(days=shifted.weekday())
    else:
        first = shifted.date().replace(day=1)
    return datetime.combine(first, time(FIRST_HOUR), tzinfo=UTC)


def _recorded(name: str, span: datetime) -> bool:
    """Whether a record of this step begins in the span, a failed one too."""
    since = span.strftime("%Y-%m-%dT%H:%M")
    found = record.records(span.strftime("%Y-%m-%d"))
    return any(item["step"] == name and item["start"][:16] >= since for item in found)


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
