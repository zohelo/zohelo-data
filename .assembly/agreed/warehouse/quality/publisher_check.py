"""Three values of a KPI, compared with those the publisher gives by another way (QUAL-006)."""

from typing import Any

FOLDER = "_control/kpi_checks/"  # <kpi>.json in the lakehouse bucket, the newest comparison


def kept(kpi: str) -> dict[str, Any] | None:
    """{"kpi", "date", "result", "text", "values"}; result is "equal", "different" or "by hand".
    None: never compared."""


def good(check: dict[str, Any] | None) -> bool:
    """May the KPI be published by this comparison? "equal", or "by hand": then the publisher has no second way,
    there is nothing to compare, and the list says so. Not when it was never compared."""
