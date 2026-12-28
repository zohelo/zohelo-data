"""The three dates of a table: the date of the publisher's data, of our last check and of the last change (CAT-004)."""

from __future__ import annotations

from datetime import UTC, date, datetime
import re
from typing import Any

COMPACT = re.compile(r"(\d{4})(\d{2})(\d{2})(?:T\d{6}Z)?")
ISO = re.compile(r"\d{4}-\d{2}(?:-\d{2})?")
NO_ANSWER = ", no answer"
NEWEST = "newest period: "


def _canonical(version: Any) -> str:
    """The date a publisher's version states as YYYY-MM-DD or YYYY-MM, or "" when it states none."""
    if not isinstance(version, str):
        return ""
    compact = COMPACT.fullmatch(version)
    if compact:
        return "-".join(compact.groups())
    return version if ISO.fullmatch(version) else ""


def stated(versions: list[str | None]) -> str:
    """The newest date the publisher states."""
    dates = [_canonical(version) for version in versions]
    return max((day for day in dates if day), default="")


def period(day: date | None, word: str) -> str:
    """The period that begins on this day."""
    if day is None:
        return ""
    if word == "annual":
        return f"{day.year}"
    if word == "semiannual":
        return f"{day.year}-S{1 if day.month <= 6 else 2}"
    if word == "quarterly":
        return f"{day.year}-Q{(day.month - 1) // 3 + 1}"
    if word == "monthly":
        return f"{day.year}-{day.month:02d}"
    return day.isoformat()


def _hold_day(hold: dict[str, Any]) -> str:
    """The day a hold was last tested, or else since when it holds."""
    for key in ("tested", "since"):
        value = hold.get(key)
        if isinstance(value, str) and value:
            return value[:10]
    return ""


def _holds_source(hold: dict[str, Any], source: str) -> bool:
    """Whether a hold names this source."""
    names = hold.get("sources")
    return isinstance(names, list) and source in names


def _is_landing(item: dict[str, Any], source: str) -> bool:
    """Whether a health entry is a landing check of this source."""
    step = item.get("step")
    return item.get("source") == source and isinstance(step, str) and step.startswith("landing.")


def _newest_check(source: str, health: list[dict[str, Any]]) -> str:
    """The day of the newest landing check of one source, or ""."""
    stamps = [
        stamp
        for item in health
        if _is_landing(item, source)
        for stamp in (item.get("last_good"), item.get("last_failed"))
        if isinstance(stamp, str) and stamp
    ]
    return max(stamps)[:10] if stamps else ""


def _source_check(source: str, health: list[dict[str, Any]], holds: list[dict[str, Any]]) -> tuple[str, bool]:
    """The newest check of one source, and whether it is a hold that gave no answer."""
    for hold in holds:
        if _holds_source(hold, source):
            return _hold_day(hold), True
    return _newest_check(source, health), False


def checked(sources: list[str], health: list[dict[str, Any]], holds: list[dict[str, Any]]) -> str:
    """The day of the newest check of these sources."""
    found = [pair for pair in (_source_check(source, health, holds) for source in sources) if pair[0]]
    if not found:
        return ""
    day, held = max(found, key=lambda pair: pair[0])
    return day + NO_ANSWER if held else day


def _data(versions: list[str | None], day: date | None, word: str) -> str:
    """The date the publisher states, else the newest period, else ""."""
    stated_day = stated(versions)
    if stated_day:
        return stated_day
    newest = period(day, word)
    return NEWEST + newest if newest else ""


def _changed(changed: int | None) -> str:
    """The day (UTC) of a timestamp in milliseconds, or "" for None."""
    if changed is None:
        return ""
    return datetime.fromtimestamp(changed / 1000, UTC).date().isoformat()


def table_dates(
    versions: list[str | None],
    day: date | None,
    word: str,
    sources: list[str],
    health: list[dict[str, Any]],
    holds: list[dict[str, Any]],
    changed: int | None,
) -> dict[str, str]:
    """The three dates of a table."""
    return {
        "data": _data(versions, day, word),
        "checked": checked(sources, health, holds),
        "changed": _changed(changed),
    }
