"""One alert per cause (OPER-009): an open issue with the label "alert".

An alert has four parts in plain words: what failed, since when, what is affected, what to do and who. For example
"stat.example does not answer since 24 Dec. 5 sources keep their last data. Nobody has to act; the next try is on 31
Dec." or "NBP needs your answer since 24 Dec. 1 source keeps its last data. The owner has to act: write to NBP."
"""

from __future__ import annotations

from datetime import UTC, date, datetime
import json
import os
import re
from typing import Any

import requests

LABEL = "alert"
WHO = ("maintainer", "the owner", "nobody")
PREFIX = {
    "maintainer": "The maintainer has to act:",
    "the owner": "The owner has to act:",
    "nobody": "Nobody has to act;",
}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
PAGE = 100  # items asked per page of GitHub
TIMEOUT = 30  # seconds for one request to GitHub
SECRET = re.compile(r"([?&][\w.-]*(?:key|token|secret|password)[\w.-]*=)[^&\s\"'<>|)]+", re.IGNORECASE)
FIELDS = re.compile(r"<!-- alert: (\{.*?\}) -->")


def raise_alert(
    cause: str, what: str, since: str, affected: str, to_do: str, who: str = "maintainer", today: str = ""
) -> None:
    """Opens the one alert of the cause, or adds a line with the day to the open one, once a day.

    cause: a short name that stays the same, such as "access:/api/x" or "publisher:stat.example". what: without a day
    and without a full stop. since and today: "YYYY-MM-DD"; today is the day of the clock when left out. to_do: for
    "nobody" what happens next. A key in an address is replaced: "https://x.example/a?key=***". requests.HTTPError when
    GitHub refuses."""
    if who not in WHO:
        raise ValueError(f"who is one of {', '.join(WHO)}")
    label = _day(today or datetime.now(UTC).date().isoformat())
    issue = _open_alert(cause)
    if issue is None:
        record = json.dumps(
            {"cause": cause, "what": what, "since": since, "affected": affected, "to_do": to_do, "who": who},
            separators=(",", ":"),
        )
        body = f"since {_day(since)}. {affected}. {_action(who, to_do)}\n{_marker(cause)}\n<!-- alert: {record} -->"
        _post(f"{_home()}/issues", {"title": _redact(what), "body": _redact(body), "labels": [LABEL]})
    elif not _said_today(issue, label):
        _post(f"{_home()}/issues/{issue['number']}/comments", {"body": f"{label}: still open."})


def close_alert(cause: str, run: str = "") -> None:
    """Closes the open alert of the cause after a good run, with a link to the run; nothing when none is open."""
    issue = _open_alert(cause)
    if issue is None:
        return
    link = _run_link(run)
    _post(f"{_home()}/issues/{issue['number']}/comments", {"body": f"Closed after a good run{_colon(link)}."})
    _patch(f"{_home()}/issues/{issue['number']}", {"state": "closed"})


def open_alerts() -> list[dict[str, Any]]:
    """Every open alert, the oldest first, with its number and fields; an issue that a person wrote has no cause."""
    issues = _pages(f"{_home()}/issues", {"state": "open", "labels": LABEL})
    return [_listed(item) for item in sorted(issues, key=lambda item: item["number"])]


def _home() -> str:
    """The address of the repository in the GitHub API."""
    return f"{os.environ['GITHUB_API_URL']}/repos/{os.environ['GITHUB_REPOSITORY']}"


def _headers() -> dict[str, str]:
    """The headers that GitHub needs for one request."""
    return {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}


def _day(day: str) -> str:
    """ "24 Dec" for "2026-12-24"."""
    parsed = date.fromisoformat(day)
    return f"{parsed.day} {MONTHS[parsed.month - 1]}"


def _action(who: str, to_do: str) -> str:
    """The sentence of what happens and who has to act, for example "The owner has to act: write to NBP."."""
    return f"{PREFIX[who]} {to_do}."


def _marker(cause: str) -> str:
    """The hidden mark in the body of an alert that names its cause."""
    return f"<!-- cause: {cause} -->"


def _redact(text: str) -> str:
    """The text with the value of every key or token in an address replaced by ***."""
    return SECRET.sub(r"\1***", text)


def _colon(link: str) -> str:
    """ ": " and the link when there is one, "" otherwise."""
    return f": {link}" if link else ""


def _run_link(run: str) -> str:
    """The address of the run: the address given, or the number of a run of this repository; "" when none."""
    if not run:
        return ""
    if run.startswith("https://"):
        return run
    return f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{run}"


def _fields(body: str) -> dict[str, Any]:
    """The fields that an alert keeps in its body; {} for an issue that a person wrote."""
    found = FIELDS.search(body)
    return json.loads(found[1]) if found else {}


def _listed(issue: dict[str, Any]) -> dict[str, Any]:
    """One open alert with its number and fields; the fields a person wrote do not give are empty."""
    return {
        "number": issue["number"],
        "cause": "",
        "what": issue["title"],
        "since": "",
        "affected": "",
        "to_do": "",
        "who": "",
        **_fields(issue["body"] or ""),
    }


def _pages(url: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    """Every item of a list in the GitHub API, page after page."""
    found: list[dict[str, Any]] = []
    page = 1
    while True:
        answer = requests.get(
            url, headers=_headers(), params={**params, "per_page": PAGE, "page": page}, timeout=TIMEOUT
        )
        answer.raise_for_status()
        items = answer.json()
        found += items
        if len(items) < PAGE:
            return found
        page += 1


def _post(url: str, body: dict[str, Any]) -> None:
    """Sends one new item to GitHub; a refusal raises HTTPError."""
    answer = requests.post(url, headers=_headers(), json=body, timeout=TIMEOUT)
    answer.raise_for_status()


def _patch(url: str, body: dict[str, Any]) -> None:
    """Changes one item of GitHub; a refusal raises HTTPError."""
    answer = requests.patch(url, headers=_headers(), json=body, timeout=TIMEOUT)
    answer.raise_for_status()


def _open_alert(cause: str) -> dict[str, Any] | None:
    """The open alert of the cause, None when there is none."""
    marker = _marker(cause)
    for issue in _pages(f"{_home()}/issues", {"state": "open", "labels": LABEL}):
        if marker in (issue["body"] or ""):
            return issue
    return None


def _said_today(issue: dict[str, Any], label: str) -> bool:
    """Whether the open alert has the line of this day already: its start or a comment that begins with the day."""
    comments = _pages(f"{_home()}/issues/{issue['number']}/comments", {})
    return f"since {label}." in (issue["body"] or "") or any(
        (item["body"] or "").startswith(f"{label}:") for item in comments
    )
