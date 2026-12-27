"""A published KPI that loses a condition keeps 14 days (KPI-014)."""

from typing import Any

DAYS = 14


def grace(before: dict[str, Any], now: dict[str, Any], reason: str, today: str) -> dict[str, Any]:
    """before: the entry kept last time, now: the entry of today without a grace, both as in status.statuses(). Answers
    the entry that counts. reason: why it is a draft now, in plain words."""
