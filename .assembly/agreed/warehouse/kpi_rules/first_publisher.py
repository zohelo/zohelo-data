"""Which publisher of a KPI comes first (KPI-006). The order is written in first_publisher.yaml, sources by name."""

from pathlib import Path


def order(kpi: str, root: Path | None = None) -> list[str]:
    """One source for each publisher of the KPI, the first one first: ["gus_bdl", "eurostat", "world_bank_wdi"]."""


def names(kpi: str, root: Path | None = None) -> list[str]:
    """The same as names of publishers: ["GUS", "Eurostat", "World Bank"]."""


def first_series(kpi: str, series: dict[str, dict[str, float]], root: Path | None = None) -> dict[str, float | None]:
    """series: source to {period: value}. The values of the first publisher in all periods of all sources; None where
    this publisher has none. A gap is never filled from another publisher."""


def check_pull_request(root: Path) -> list[str]:
    """For example "births: which comes first? GUS, Eurostat"."""
