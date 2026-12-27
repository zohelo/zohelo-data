"""The planned and the real date of the next release of every KPI (OPER-018)."""

from typing import Any

FILE = "_control/releases.json"


def calendar(
    kpis: list[dict[str, Any]], announced: dict[str, str], arrived: dict[str, str], today: str
) -> list[dict[str, Any]]:
    """One entry per KPI: {"kpi", "planned", "real", "state"}. Dates are "YYYY-MM-DD", or "" when there is none.

    kpis: {"kpi", "source"}; announced: KPI to planned date; arrived: KPI to the date of the file with the new value.
    state is "planned", "arrived", "waiting <n> days" or "no date announced"."""


def read() -> list[dict[str, Any]]:
    """The kept calendar."""


def main() -> int:
    """Makes the calendar from silver.releases and keeps it."""
