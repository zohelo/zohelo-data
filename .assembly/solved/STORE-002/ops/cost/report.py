"""The monthly report of storage and cost (STORE-002): storage, requests and cost of a month, against the month
before."""

from __future__ import annotations

from typing import Any

from ops.platform_inventory import FREE_GB, USD_PER_GB_MONTH

TOLERANCE_PERCENT = 10  # the two request counts may differ by this much before the report says so


def report(month: str, numbers: dict[str, Any], before: dict[str, Any] | None, day: int, days: int) -> dict[str, Any]:
    """The report of a month on day `day` of `days`, with the numbers of the month before or "No earlier month"."""
    storage_usd = round(max(0.0, numbers["storage_gb"] - FREE_GB) * USD_PER_GB_MONTH, 2)
    forecast_usd = round(numbers["cost_usd"] / day * days, 2)
    return {
        **numbers,
        "month": month,
        "storage_usd": storage_usd,
        "forecast_usd": forecast_usd,
        "notes": _notes(numbers["requests"], numbers["requests_cloudflare"]),
        "before": before if before is not None else "No earlier month",
    }


def _notes(ours: int, cloudflare: int | None) -> list[str]:
    """The notes on the difference between our count of requests and the count of Cloudflare."""
    if cloudflare is None:
        return ["the count of Cloudflare is not known"]
    percent = abs(ours - cloudflare) / cloudflare * 100
    if percent <= TOLERANCE_PERCENT:
        return []
    word = "lower" if ours < cloudflare else "higher"
    return [f"our count is {round(percent)} percent {word}"]
