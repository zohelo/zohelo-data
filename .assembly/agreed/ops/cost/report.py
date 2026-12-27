"""The monthly report of storage and cost (STORE-002)."""

from typing import Any

FILE = "_control/cost/{month}.json"  # month: "2026-12"


def report(month: str, numbers: dict[str, Any], before: dict[str, Any] | None, day: int, days: int) -> dict[str, Any]:
    """The report of a month on day `day` of `days`.

    numbers: {"storage_gb", "requests", "requests_cloudflare", "minutes", "by_cause": {cause: requests}, "cost_usd"}.
    Answers the same names and "storage_usd", "forecast_usd", "notes" (list of texts), "before" (numbers of the month
    before, or the text "No earlier month")."""


def days(count: int) -> list[dict[str, Any]]:
    """The last days with a number, the oldest first: {"date", "requests", "by_cause": {cause: requests}}."""


def main() -> int:
    """Makes and keeps the report of the month."""
