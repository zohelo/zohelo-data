"""Asks the portal whether it answers (OPER-048): "check" asks three times and raises or closes the alerts.

`python -m ops.runs.undo_portal check` is the last step before the release in deploy-portal.yml. It asks
https://data.zohelo.com/ and https://zohelo-data.pages.dev/api/health for a redirect to the sign-in, and
https://data.zohelo.com/api/programs/search with the key for programs (PORTAL_CHECK_KEY_ID, PORTAL_CHECK_KEY). All
requests go through the package requests and follow no redirect (allow_redirects=False).

Alerts through ops/alerts/cause.py: "portal:key" for the owner when the key for programs is refused. A good check closes
"portal:key" and "portal:undone".
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import os
import time

import requests

from ops.alerts import cause

ATTEMPTS = 3  # rounds of questions before the portal is called down
WAIT = 20  # seconds between two rounds
TIMEOUT = 30  # seconds for one request to the portal
DOOR = "https://data.zohelo.com/"
HEALTH = "https://zohelo-data.pages.dev/api/health"
BEHIND = "https://data.zohelo.com/api/programs/search"
SEARCH = {"q": "gdp"}
SIGN_IN = "cloudflareaccess.com"
HEADER_ID = "CF-Access-Client-Id"
HEADER_KEY = "CF-Access-Client-Secret"


def _ask(url: str, headers: dict[str, str] | None = None, params: dict[str, str] | None = None) -> requests.Response:
    """One question to the portal that follows no redirect."""
    return requests.get(url, headers=headers, params=params, allow_redirects=False, timeout=TIMEOUT)


def _redirected(answer: requests.Response) -> bool:
    """Whether the answer is a redirect to the sign-in."""
    return answer.status_code == 302 and SIGN_IN in answer.headers.get("Location", "")


def _attempt(key_id: str, key: str) -> str:
    """One round of questions: "good", "refused" when the key is refused, or "failed"."""
    for url in (DOOR, HEALTH):
        if not _redirected(_ask(url)):
            return "failed"
    if not (key_id and key):
        return "good"
    answer = _ask(BEHIND, headers={HEADER_ID: key_id, HEADER_KEY: key}, params=SEARCH)
    if answer.status_code in (401, 403) or _redirected(answer):
        return "refused"
    return "good" if answer.status_code == 200 else "failed"


def _refused() -> None:
    """Opens the alert that the key for programs is refused; nothing is put back."""
    cause.raise_alert(
        "portal:key",
        "the key for programs is refused",
        datetime.now(UTC).date().isoformat(),
        "The check cannot ask the portal behind the sign-in; nothing was put back",
        "make a new key for programs (ACCESS-010) and store it as PORTAL_CHECK_KEY_ID and PORTAL_CHECK_KEY",
        who="the owner",
    )


def _passed(key_id: str, key: str) -> int:
    """Closes the alerts after a good check and says what was not asked; 0."""
    if not (key_id and key):
        print("the portal itself was not asked: no key")
    cause.close_alert("portal:undone")
    cause.close_alert("portal:key")
    return 0


def _check(key_id: str, key: str) -> int:
    """Asks the portal up to three times: 0 when it answers or the key is refused, 1 when it does not answer."""
    for number in range(ATTEMPTS):
        result = _attempt(key_id, key)
        if result == "refused":
            _refused()
            return 0
        if result == "good":
            return _passed(key_id, key)
        if number < ATTEMPTS - 1:
            time.sleep(WAIT)
    print("the portal does not answer: the three questions were not all good")
    return 1


def main(arguments: list[str] | None = None) -> int:
    """The way that the command names: "check"."""
    parser = argparse.ArgumentParser(description="Asks the portal whether it answers.")
    parser.add_argument("way", choices=["check"], help="check: ask the portal three times")
    parser.parse_args(arguments)
    return _check(os.environ.get("PORTAL_CHECK_KEY_ID", ""), os.environ.get("PORTAL_CHECK_KEY", ""))


if __name__ == "__main__":
    raise SystemExit(main())
