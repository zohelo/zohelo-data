"""Counts the sign-ins at the portal of the last 24 hours and opens or closes the alert of refused ones (ACCESS-012).

Asks Cloudflare Access for the number of the application zohelo-data-portal and for the record of sign-ins of the last
24 hours, page after page. Prints one line with the allowed and the refused sign-ins. The line and the alert hold no
account, no address of the internet and no country.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import os
from typing import Any

import requests

from ops.alerts.cause import close_alert, raise_alert

API = "https://api.cloudflare.com/client/v4"
PORTAL = "zohelo-data-portal"
HOURS = 24  # the time the record is read for
PAGE = 1000  # entries asked per page of the record
REFUSED_LIMIT = 10  # more refused sign-ins than this raise the alert
TIMEOUT = 30  # seconds for one request to Cloudflare
NO_RIGHT = 403  # the status of Cloudflare when the key may not read the record


def main() -> int:
    """Counts the sign-ins of the last 24 hours and sets the alerts; 0 when the program ends, also without the right."""
    uid = _portal_uid()
    until = datetime.now(UTC)
    try:
        entries = _record(until - timedelta(hours=HOURS), until)
    except requests.HTTPError as fault:
        if fault.response is None or fault.response.status_code != NO_RIGHT:
            raise
        _no_right()
        return 0
    allowed, refused = _count(entries, uid)
    print(f"sign-ins of the last {HOURS} hours: {allowed} allowed, {refused} refused")
    _alert(refused)
    close_alert("sign-in:record")
    return 0


def _get(url: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    """The result of one GET to Cloudflare; a refusal raises HTTPError."""
    answer = requests.get(
        url,
        headers={"Authorization": f"Bearer {os.environ['PLATFORM_DEPLOY_TOKEN']}"},
        params=params,
        timeout=TIMEOUT,
    )
    answer.raise_for_status()
    return answer.json()["result"]


def _portal_uid() -> str:
    """The number of the application zohelo-data-portal; a stop when Cloudflare does not list it."""
    account = os.environ["PLATFORM_ACCOUNT_ID"]
    for app in _get(f"{API}/accounts/{account}/access/apps", {}):
        if app["name"] == PORTAL:
            return app["id"]
    raise ValueError(f"no application named {PORTAL}")


def _stamp(moment: datetime) -> str:
    """The time as Cloudflare reads it, for example "2026-12-26T14:47:00Z"."""
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _record(since: datetime, until: datetime) -> list[dict[str, Any]]:
    """Every sign-in between the two times, page after page until a page is not full."""
    account = os.environ["PLATFORM_ACCOUNT_ID"]
    url = f"{API}/accounts/{account}/access/logs/access_requests"
    window = {"since": _stamp(since), "until": _stamp(until), "per_page": PAGE}
    found: list[dict[str, Any]] = []
    page = 1
    while True:
        items = _get(url, {**window, "page": page})
        found += items
        if len(items) < PAGE:
            return found
        page += 1


def _count(entries: list[dict[str, Any]], uid: str) -> tuple[int, int]:
    """The sign-ins allowed and the sign-ins refused at the application with this number."""
    mine = [entry for entry in entries if entry["app_uid"] == uid]
    allowed = sum(1 for entry in mine if entry["allowed"])
    return allowed, len(mine) - allowed


def _alert(refused: int) -> None:
    """Opens the alert of refused sign-ins when there are more than the limit, closes it otherwise."""
    if refused <= REFUSED_LIMIT:
        close_alert("sign-in:refused")
        return
    raise_alert(
        "sign-in:refused",
        f"{refused} sign-ins at the portal were refused in the last {HOURS} hours",
        datetime.now(UTC).date().isoformat(),
        "people who want to sign in to the portal are refused",
        "look at the refused sign-ins in the access logs of Cloudflare",
        who="the owner",
    )


def _no_right() -> None:
    """Opens the alert that the key may not read the record; the refused sign-ins are then not known."""
    raise_alert(
        "sign-in:record",
        "the deploy key needs the right Access: Audit Logs Read",
        datetime.now(UTC).date().isoformat(),
        "the sign-ins refused at the portal are not counted",
        "give the deploy key the right Access: Audit Logs Read",
        who="maintainer",
    )


if __name__ == "__main__":
    raise SystemExit(main())
