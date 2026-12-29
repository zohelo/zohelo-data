"""Who may open the explorer (EXPL-017): the setting in warehouse/explorer/audience.yaml, read by this module."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import yaml

SETTING = "warehouse/explorer/audience.yaml"
REPOSITORY = Path(__file__).resolve().parents[2]


def read_setting(root: Path | None = None) -> dict[str, Any] | None:
    """The setting below root, the repository when root is None; None when the file does not exist."""
    file = (REPOSITORY if root is None else root) / SETTING
    if not file.is_file():
        return None
    with file.open(encoding="utf-8") as handle:
        said = yaml.safe_load(handle)
    if not isinstance(said, dict):
        raise ValueError(f"{SETTING} is not a mapping")
    return said


def approved(said: dict[str, Any]) -> bool:
    """True when the setting holds the day on which the owner said yes."""
    return isinstance(said.get("approved_by_owner"), date)


def everyone(root: Path | None = None) -> bool:
    """True only for "everyone" with the day of the owner's yes; a missing or unknown setting raises ValueError."""
    said = read_setting(root)
    if said is None:
        raise ValueError(f"{SETTING} is missing")
    if said.get("audience") == "owner":
        return False
    if said.get("audience") == "everyone" and approved(said):
        return True
    raise ValueError(f"{SETTING}: audience is owner or everyone, with the day of the yes for everyone")


def check_pull_request(root: Path) -> list[str]:
    """The problems of the setting below root for a check of a pull request; an empty list when all is right."""
    said = read_setting(root)
    if said is None:
        return []
    audience = said.get("audience")
    if audience == "owner":
        return []
    if audience == "everyone":
        if approved(said):
            return []
        return [f"{SETTING}: everyone needs approved_by_owner, the day on which the owner said yes"]
    return [f"{SETTING}: audience is owner or everyone"]
