"""The weekly list of the parts we use that are 12 months old or more without a written reason (OPER-013).

A part is listed when the version in use, as pinned in requirements.txt, was published 13 whole months ago or more. A
part whose line in requirements.in holds "# old on purpose: <why>" is not looked at. PyPI answers the day of each
version. An alert of the cause "parts:old" lists the parts; it is closed when none is listed.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
import re

import requests

from ops.alerts.cause import close_alert, raise_alert

ROOT = Path(__file__).resolve().parents[2]
CAUSE = "parts:old"
OLD_FROM_MONTHS = 13
PYPI = "https://pypi.org/pypi/{name}/json"
TIMEOUT = 30


def main(today: str = "") -> int:
    """Lists the old parts of the day, opens or closes their alert; 1 when PyPI fails for one part, else 0."""
    day = date.fromisoformat(today) if today else date.today()
    versions = _in_use(ROOT)
    old: list[str] = []
    failed: list[str] = []
    for name in _wanted(ROOT):
        if name not in versions:
            print(f"::warning::{name} is not pinned in requirements.txt")
            failed.append(name)
            continue
        try:
            age = _age(name, versions[name], day)
        except requests.HTTPError:
            print(f"::warning::PyPI does not answer for {name}")
            failed.append(name)
            continue
        if age >= OLD_FROM_MONTHS:
            print(f"{name} listed: {age} months old")
            old.append(name)
    if old:
        raise_alert(
            CAUSE,
            "parts older than 12 months: " + ", ".join(old),
            day.isoformat(),
            "the parts we use",
            "Renew each part or write its reason beside it in requirements.in: # old on purpose: <why>.",
            who="maintainer",
            today=day.isoformat(),
        )
    elif not failed:
        close_alert(CAUSE)
    return 1 if failed else 0


def _wanted(root: Path) -> list[str]:
    """The parts of requirements.in that have no written reason."""
    names: list[str] = []
    for line in (root / "requirements.in").read_text(encoding="utf-8").splitlines():
        match = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", line)
        if match and not re.search(r"old on purpose:\s*\w", line.partition("#")[2]):
            names.append(match[0])
    return names


def _in_use(root: Path) -> dict[str, str]:
    """The version of each part pinned in requirements.txt."""
    text = (root / "requirements.txt").read_text(encoding="utf-8")
    return dict(re.findall(r"^([A-Za-z0-9][\w.-]*)==([\w.+!-]+)", text, flags=re.MULTILINE))


def _age(name: str, version: str, day: date) -> int:
    """The whole months from the day the version was first published up to day."""
    response = requests.get(PYPI.format(name=name), timeout=TIMEOUT)
    response.raise_for_status()
    files = response.json()["releases"][version]
    released = min(date.fromisoformat(item["upload_time_iso_8601"][:10]) for item in files)
    months = (day.year - released.year) * 12 + day.month - released.month
    return months - int(day.day < released.day)
