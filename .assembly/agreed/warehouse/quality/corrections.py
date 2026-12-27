"""Every correction of a published value (QUAL-008)."""

from typing import Any

FOLDER = "_control/corrections/"  # <YYYY-MM-DD>.json in the lakehouse bucket, a list of the records of that day


def records(since: str = "") -> list[dict[str, Any]]:
    """{"kpi", "source", "area", "members", "period", "old", "new", "date", "by"} of every correction from that day on,
    the oldest day first. members is "" or "age=Y0,sex=F". by is "publisher" or "we". new is None for a value that is no
    longer published though its series still is."""
