"""Which runs are due: times, calendar of releases and entries.

Moved here from ingestion/common/scheduler.py by OPER-022.
Holds, unchanged: CATCH_UP_DAYS, FIELDS, _field, parse, matches, due, periodic, last_slot, next_slot.
"""

from __future__ import annotations

from datetime import datetime, timedelta

FIELDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))


def _field(spec: str, low: int, high: int) -> set[int]:
    values: set[int] = set()
    for part in spec.split(","):
        part, _, step = part.partition("/")
        if part == "*":
            start, end = low, high
        elif "-" in part:
            start, end = (int(x) for x in part.split("-"))
        else:
            start = end = int(part)
        if not (low <= start <= end <= high or (high == 6 and end == 7)):
            raise ValueError(f"cron value out of range: {spec}")
        values.update(range(start, end + 1, int(step or 1)))
    return {0 if high == 6 and v == 7 else v for v in values}


def parse(cron: str) -> list[set[int]]:
    parts = cron.split()
    if len(parts) != 5:
        raise ValueError(f"cron needs 5 fields: {cron!r}")
    return [_field(p, lo, hi) for p, (lo, hi) in zip(parts, FIELDS, strict=False)]


def matches(fields: list[set[int]], when: datetime) -> bool:
    minute, hour, day, month, weekday = fields
    return (
        when.minute in minute
        and when.hour in hour
        and when.day in day
        and when.month in month
        and (when.weekday() + 1) % 7 in weekday
    )


def due(cron: str, now: datetime, window_minutes: int = 60) -> bool:
    """True when the cron time fell in (now - window, now]."""
    fields = parse(cron)
    start = now.replace(second=0, microsecond=0)
    return any(matches(fields, start - timedelta(minutes=m)) for m in range(window_minutes))


CATCH_UP_DAYS = 32  # how far back the latest slot of a periodic schedule is searched


def periodic(cron: str) -> bool:
    """A schedule that does not fire every day (day-of-month or weekday restricted)."""
    _, _, day, _, weekday = parse(cron)
    return len(day) < 31 or len(weekday) < 7


def last_slot(cron: str, end: datetime) -> datetime | None:
    """The latest cron minute at or before ``end`` within CATCH_UP_DAYS."""
    fields = parse(cron)
    day = end.replace(second=0, microsecond=0)
    for back in range(CATCH_UP_DAYS + 1):
        date = day - timedelta(days=back)
        for hour in sorted(fields[1], reverse=True):
            for minute in sorted(fields[0], reverse=True):
                when = date.replace(hour=hour, minute=minute)
                if when <= end and matches(fields, when):
                    return when
    return None


def next_slot(cron: str, start: datetime) -> datetime | None:
    """The earliest cron minute strictly after ``start`` within CATCH_UP_DAYS (mirror of last_slot)."""
    fields = parse(cron)
    day = start.replace(second=0, microsecond=0)
    for forward in range(CATCH_UP_DAYS + 1):
        date = day + timedelta(days=forward)
        for hour in sorted(fields[1]):
            for minute in sorted(fields[0]):
                when = date.replace(hour=hour, minute=minute)
                if when > start and matches(fields, when):
                    return when
    return None
