"""Estimates how long the restore of all tables from the original files takes, in days (OPER-027)."""

from __future__ import annotations

from typing import Any

GOAL = 7  # days: an estimate above this gets an alert
LAST = 4  # the number of the last trials that give the speed
DAY = 1440  # minutes in a day


def estimate(trials: list[dict[str, Any]], sizes: dict[str, int]) -> dict[str, Any]:
    """The days all sources take and the 3 sources that take longest, from the speed of the last trials."""
    known = [trial for trial in trials if trial["source"] in sizes]
    last = sorted(known, key=lambda trial: trial["date"])[-LAST:]
    if not last:
        return {"days": 0, "longest": []}
    done_bytes = sum(sizes[trial["source"]] for trial in last)
    done_minutes = sum(trial["minutes"] for trial in last)
    numerator = sum(sizes.values()) * done_minutes
    days = -(-numerator // (done_bytes * DAY))
    longest = sorted(sizes, key=lambda name: (-sizes[name], name))[:3]
    return {"days": days, "longest": longest}


def text(found: dict[str, Any]) -> str:
    """The estimate as one line: the days and the goal, or that no trial is there yet."""
    if found["days"] == 0:
        return f"no trial yet, goal {GOAL}"
    return f"about {found['days']} days, goal {GOAL}"
