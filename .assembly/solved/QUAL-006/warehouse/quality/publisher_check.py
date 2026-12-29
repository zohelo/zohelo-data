"""Compares three values of a KPI with those the publisher gives by another way (QUAL-006)."""

from __future__ import annotations

from typing import Any

Values = dict[str, float]


def _decimals_of(value: float) -> int:
    """The number of decimals a value is written with."""
    text = str(value)
    return len(text.split(".")[1]) if "." in text else 0


def _rounded(value: float | None, decimals: int) -> float | None:
    """The value rounded to these decimals; None stays None."""
    return None if value is None else round(value, decimals)


def _periods(ours: Values) -> list[str]:
    """The oldest, the one before the newest and the newest period of ours; all of them when there are fewer than
    three."""
    keys = sorted(ours)
    if len(keys) < 3:
        return keys
    return [keys[0], keys[-2], keys[-1]]


def _part(item: dict[str, Any]) -> str:
    """One difference as text, for example "2026-10, ours 5.1, theirs 5.2"."""
    theirs = "missing" if item["theirs"] is None else item["theirs"]
    return f"{item['period']}, ours {item['ours']}, theirs {theirs}"


def compare(kpi: str, ours: Values, theirs: Values, today: str) -> dict[str, Any]:
    """The kept result of comparing three values of ours with those of the publisher."""
    if not ours:
        return {"kpi": kpi, "date": today, "result": "different", "text": "no values of ours", "values": []}
    decimals = max(_decimals_of(value) for value in ours.values())
    values: list[dict[str, Any]] = [
        {
            "period": period,
            "ours": round(ours[period], decimals),
            "theirs": _rounded(theirs.get(period), decimals),
        }
        for period in _periods(ours)
    ]
    differences = [_part(item) for item in values if item["theirs"] != item["ours"]]
    if not differences:
        text = f"equal, {len(values)} of {len(values)}"
        return {"kpi": kpi, "date": today, "result": "equal", "text": text, "values": values}
    text = "different: " + "; ".join(differences)
    return {"kpi": kpi, "date": today, "result": "different", "text": text, "values": values}


def good(check: dict[str, Any] | None) -> bool:
    """True when the comparison allows publishing: "equal", or "by hand" when the publisher has no second way."""
    return check is not None and check["result"] in ("equal", "by hand")
