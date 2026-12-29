"""Known weaknesses of the three repositories have a date: 14 days if high or critical, else 90 (ACCESS-004).

main prints the open weaknesses with what is left of their time, raises an alert for the maintainer when one is late,
and closes the alert of a weakness that was repaired at most 30 days ago.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import os
import sys
from typing import Any

from ops.alerts import cause
from ops.security_alerts import KINDS, ORG, REPOS, Api, describe

URGENT = ("high", "critical")
URGENT_DAYS = 14
OTHER_DAYS = 90
GONE_DAYS = 30
STAMP = "%Y-%m-%dT%H:%M:%SZ"


def window(severity: str) -> int:
    """Days a weakness of this severity may stay open."""
    return URGENT_DAYS if severity in URGENT else OTHER_DAYS


def words(left: int) -> str:
    """What is left of the time, in words: "due in 4 days", "due today", "1 day late"."""
    if left > 1:
        return f"due in {left} days"
    if left == 1:
        return "due in 1 day"
    if left == 0:
        return "due today"
    if left == -1:
        return "1 day late"
    return f"{-left} days late"


def due_day(severity: str, found: str) -> date:
    """The day a weakness found on the day found (YYYY-MM-DD) is due."""
    return date.fromisoformat(found) + timedelta(days=window(severity))


def due(severity: str, found: str, today: str) -> str:
    """What is left of the time of a weakness of this severity found on found, seen on today."""
    return words((due_day(severity, found) - date.fromisoformat(today)).days)


def repaired_recently(entry: dict[str, Any], now: datetime) -> bool:
    """True when a weakness that is no longer open was changed at most 30 days ago."""
    changed = datetime.strptime(entry["updated_at"], STAMP).replace(tzinfo=UTC)
    return now - changed <= timedelta(days=GONE_DAYS)


def sort_one(repo: str, kind: str, entry: dict[str, Any], now: datetime) -> None:
    """Prints an open weakness and raises its alert when it is late; closes the alert of a repaired one."""
    name = f"weakness:{repo}:{kind}-{entry['number']}"
    if entry["state"] != "open":
        if repaired_recently(entry, now):
            cause.close_alert(name)
        return
    found = describe(kind, entry)
    day_due = due_day(found["severity"], entry["created_at"][:10])
    print(f"{repo} {found['name']} ({found['severity']}): {words((day_due - now.date()).days)}")
    if day_due < now.date():
        cause.raise_alert(
            name,
            f"{found['name']} ({found['severity']}) is late",
            day_due.isoformat(),
            repo,
            "fix or patch it",
        )


def sort_list(api: Api, repo: str, kind: str, now: datetime) -> bool:
    """Reads one list of one repository and sorts its weaknesses; False when the list cannot be read."""
    try:
        entries = api.pages(f"/repos/{ORG}/{repo}/{KINDS[kind]}")
    except PermissionError as fault:
        print(f"{repo} {kind}: {fault}", file=sys.stderr)
        return False
    for entry in entries:
        sort_one(repo, kind, entry, now)
    return True


def main() -> int:
    """Runs the weekly check; 1 when a list could not be read, else 0."""
    token = os.environ.get("GH_PROJECT_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        print("no GitHub token (GH_PROJECT_TOKEN)", file=sys.stderr)
        return 1
    api = Api(token, apply=False)
    now = datetime.now(UTC)
    readable = [sort_list(api, repo, kind, now) for repo in REPOS for kind in KINDS]
    return 0 if all(readable) else 1
