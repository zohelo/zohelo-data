"""Looks once a day whether private vulnerability reporting is open on GitHub, and keeps its alert in step."""

from __future__ import annotations

from datetime import UTC, datetime
import time

import requests

from ops.alerts import cause

ADDRESS = "https://api.github.com/repos/zohelo/zohelo-data/private-vulnerability-reporting"
CAUSE = "security:reporting"
TRIES = 3  # asks GitHub this many times before it says that the answer is not known
TIMEOUT = 30  # seconds for one request to GitHub
WAIT = 60  # seconds between two tries


def look() -> int:
    """Asks GitHub once and opens or closes the alert to match; 0 also when GitHub gives no answer."""
    today = datetime.now(UTC).date().isoformat()
    enabled = _answer()
    if enabled is None:
        print("private reports: not known")
    elif enabled:
        cause.close_alert(CAUSE)
        print("private reports: on")
    else:
        cause.raise_alert(
            CAUSE,
            "Private vulnerability reporting is switched off",
            today,
            "Weaknesses cannot be reported in private, as .github/SECURITY.md asks",
            "switch it on in Settings, Advanced Security, Private vulnerability reporting, Enable",
            who="the owner",
            today=today,
        )
        print("private reports: off")
    return 0


def _answer() -> bool | None:
    """GitHub's setting, True or False; None when GitHub gives no answer in TRIES tries."""
    for attempt in range(TRIES):
        if attempt:
            time.sleep(WAIT)
        try:
            answer = requests.request("GET", ADDRESS, timeout=TIMEOUT)
            answer.raise_for_status()
        except requests.RequestException:
            continue
        return _enabled(answer)
    return None


def _enabled(answer: requests.Response) -> bool:
    """The flag "enabled" that GitHub gives: true or false."""
    enabled = answer.json()["enabled"]
    if not isinstance(enabled, bool):
        raise ValueError(f"GitHub gives enabled as {enabled!r}, not true or false")
    return enabled
