"""A KPI is complete or a draft (KPI-002)."""

from pathlib import Path

PARTS = ("definition_pl", "definition_en", "unit", "frequency", "subject", "series", "question")


def missing(kpi: str, root: Path | None = None) -> list[str]:
    """The names of PARTS that the KPI does not have; empty when it is complete."""


def drafts(root: Path | None = None) -> dict[str, list[str]]:
    """Every KPI that is not complete, with what is missing."""


def check_pull_request(root: Path) -> list[str]:
    """ "<a> and <b>: same meaning" for two KPIs with the same series, unit and breakdown, and "<kpi>: <part>" for a KPI
    that is published though a part is missing. A draft is no fault."""
