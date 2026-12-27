"""What is published is decided by a script (KPI-013, KPI-014)."""

from pathlib import Path
from typing import Any

FILE = "_control/kpi_status.json"  # the kept answers of statuses(), in the lakehouse bucket
CONDITIONS = ("definitions", "unit", "subject", "series", "range", "terms", "comparison", "held back")


def conditions(kpi: str, root: Path | None = None) -> dict[str, str]:
    """Every condition with "" when it is met, else the reason in plain words."""


def statuses(before: dict[str, Any], today: str, root: Path | None = None) -> dict[str, dict[str, Any]]:
    """{"status", "text", "failed", "since"} for every KPI of the list kpi. status is "published" or "draft"; text is
    "published", "draft: range, terms" or, in its 14 days, "will be hidden on 15 Jan: differs from the publisher";
    failed holds the names of the conditions; since is the day of this status, or of the first failure in the 14
    days."""


def published() -> set[str]:
    """The KPIs that may be published now: by FILE, or by the column status of the list kpi while the script does not
    decide yet (decides: false in held_back.yaml, or no FILE)."""
