"""Rhythm and silence checks for approved sources."""

from __future__ import annotations

from typing import Any

RHYTHMS: dict[str, tuple[int, str]] = {
    "daily": (1, "a day"),
    "weekly": (7, "a week"),
    "monthly": (31, "a month"),
    "quarterly": (92, "a quarter"),
    "half-yearly": (184, "half a year"),
    "yearly": (366, "a year"),
    "five-yearly": (1827, "five years"),
    "irregular": (1, ""),
}


def check(entry: dict[str, Any]) -> list[str]:
    """Return list of error messages for an approved register entry."""
    errors: list[str] = []
    releases = entry.get("releases")
    if not isinstance(releases, str) or releases not in RHYTHMS:
        errors.append("releases")
    silence = entry.get("longest_silence_days")
    if not isinstance(silence, int) or silence < 1:
        errors.append("longest_silence_days")
        return errors
    if isinstance(releases, str) and releases in RHYTHMS:
        min_days, label = RHYTHMS[releases]
        if silence < min_days:
            errors.append(f"{silence} days is shorter than {label}")
    return errors


def state(entry: dict[str, Any]) -> dict[str, Any]:
    """Extract state mapping from a valid entry."""
    releases: str = entry["releases"]
    silence: int = entry["longest_silence_days"]
    return {"releases": releases, "silence": silence}
