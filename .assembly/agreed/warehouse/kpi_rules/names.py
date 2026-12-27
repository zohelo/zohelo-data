"""The names of KPIs in plain words (KPI-005)."""

from pathlib import Path


def plain(name: str) -> bool:
    """False for an empty name and for one that is only a code, such as "UNE_RT_M"."""


def check_pull_request(root: Path) -> list[str]:
    """ "<kpi>: the name <name> is only a code" and "<kpi>: no name in Polish", also "in English"."""
