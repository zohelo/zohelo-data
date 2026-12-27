"""The days in a row on which nothing needed a person (OPER-010); "quiet" in _control/health.json."""

from typing import Any

GOAL = 14


def quiet_days(alerts: list[dict[str, Any]], before: dict[str, Any] | None, today: str) -> dict[str, Any]:
    """{"days", "goal", "last_break", "day"}: days since the last day on which an alert asked a person to act.

    alerts: ops/alerts/cause.py, open_alerts. An alert asks a person unless "who" is "nobody"; as long as one is open,
    days is 0, "day" is today and "last_break" the "what" of the newest. before: the kept answer; none means that the
    count begins today."""
