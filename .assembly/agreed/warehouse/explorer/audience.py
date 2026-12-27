"""Who may open the explorer (EXPL-017): warehouse/explorer/audience.yaml, {audience: owner} or, with the yes of the owner,
{audience: everyone, approved_by_owner: 2027-02-01}."""

from pathlib import Path


def everyone(root: Path | None = None) -> bool:
    """True only for "everyone" with the day on which the owner said yes. Anything else is an error or False."""


def check_pull_request(root: Path) -> list[str]:
    """ "warehouse/explorer/audience.yaml: everyone needs approved_by_owner, the day on which the owner said yes"."""
