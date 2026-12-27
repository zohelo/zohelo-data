"""The key figures of docs/domains and the KPIs (KPI-008). The list is key_figures.yaml."""

from pathlib import Path


def states(root: Path | None = None) -> list[dict[str, str]]:
    """{"domain", "figure", "state", "text"} for every entry, in the order of the list. state is "there", "draft" or
    "missing"; text is "there: gdp_volume_growth", "draft: core_inflation, lacks question" or "missing: <reason>"."""


def check_pull_request(root: Path) -> list[str]:
    """For example "economy, Exports: not in the list"."""
