"""The alerts that come from the states of the sources (OPER-009), raised and closed through ops/alerts/cause.py."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
import re
from typing import Any

from ops.alerts.cause import _home, _patch, close_alert, open_alerts, raise_alert

QUIET = ("good", "ended", "on hold")  # states that raise no alert
HOST = re.compile(r"https?://([\w.-]+)|host='([\w.-]+)'|\bat ([\w.-]+)$")  # the server that a reason names
SILENCE = re.compile(r"Max retries|timed out|Time-out|Connection|\b5\d\d\b")  # a server that does not answer
OLD = "Pipeline failed: "  # the title of the alerts of the old kind, which the causes replace


def causes(health: dict[str, Any]) -> list[dict[str, Any]]:
    """The present problems of _control/health.json, each with the arguments of raise_alert, "day" and "sources".

    Sources whose reason names the same server that does not answer (no connection, a time limit, or an answer from 500
    to 599) are one cause, "publisher:<server>", who "nobody". Every other source that is not good is "source:<source>".
    A source that is "waiting" has who "the owner". One that is "ended" is no cause, nor is one "on hold": its publisher
    has the alert "hold:<publisher>" of FETCH-006."""
    publishers: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    found: list[dict[str, Any]] = []
    for item in health["sources"]:
        if item["step"] or item["state"] in QUIET:
            continue
        host = _host(item["reason"])
        if host and SILENCE.search(item["reason"]):
            publishers[host].append(item)
        else:
            found.append(_source_cause(item))
    return [*found, *(_publisher_cause(host, items) for host, items in publishers.items())]


def sync(health: dict[str, Any]) -> None:
    """Makes the open alerts equal to `causes`: opens, adds the day of a new failure ("last_failed"), closes what is
    good again. Touches only the causes "publisher:" and "source:" and the alerts of the old kind, whose title begins
    with "Pipeline failed: ", these only for the sources that the file knows."""
    found = causes(health)
    for item in found:
        raise_alert(
            item["cause"], item["what"], item["since"], item["affected"], item["to_do"], item["who"], today=item["day"]
        )
    _close_gone({item["cause"] for item in found}, _good_run(health))
    _close_old({item["source"] for item in health["sources"]})


def _host(reason: str) -> str:
    """The server that a reason names, "" when it names none."""
    found = HOST.search(reason)
    return next((part for part in found.groups() if part), "") if found else ""


def _line(item: dict[str, Any]) -> str:
    """The line of one source in an alert: "- fao: reason"."""
    return f"- {item['source']}: {item['reason']}"


def _kept(count: int) -> str:
    """How many sources keep their last data, in the words of the alert."""
    return "1 source keeps its last data" if count == 1 else f"{count} sources keep their last data"


def _day(day: str) -> str:
    """ "31 Dec" for "2026-12-31T12:40Z"."""
    parsed = date.fromisoformat(day[:10])
    return f"{parsed.day} {parsed:%b}"


def _good_run(health: dict[str, Any]) -> str:
    """The run of the good source that ran last; "" when no source is good."""
    good = [item for item in health["sources"] if item["state"] == "good"]
    return max(good, key=lambda item: item["last_good"])["run"] if good else ""


def _close_gone(current: set[str], run: str) -> None:
    """Closes the open alerts of a publisher or a source that has no problem now, with a link to the good run."""
    for item in open_alerts():
        if item["cause"] not in current and item["cause"].startswith(("publisher:", "source:")):
            close_alert(item["cause"], run)


def _close_old(known: set[str]) -> None:
    """Closes the open alerts of the old kind, whose title is "Pipeline failed: <source> · <run>", once a run of the
    source is `known`: from then on its cause tells the problem. Before that, nothing else says that it fails."""
    for item in open_alerts():
        source = item["what"].removeprefix(OLD).split(" · ")[0]
        if not item["cause"] and item["what"].startswith(OLD) and source in known:
            _patch(f"{_home()}/issues/{item['number']}", {"state": "closed"})


def _source_cause(item: dict[str, Any]) -> dict[str, Any]:
    """The alert of one source that has a problem of its own, or that waits for a person."""
    return {
        "cause": f"source:{item['source']}",
        "what": f"{item['source']} has a problem",
        "since": item["since"][:10],
        "affected": _kept(1),
        "to_do": f"read the reason below.\n{_line(item)}",
        "who": "the owner" if item["state"] == "waiting" else "maintainer",
        "day": item["last_failed"][:10],
        "sources": [item["source"]],
    }


def _publisher_cause(host: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """The alert of one server that does not answer, with one line for each of its sources."""
    planned = sorted(item["next_run"] for item in items if item["next_run"])
    when = f"the next try is on {_day(planned[0])}." if planned else "the next try is not planned."
    return {
        "cause": f"publisher:{host}",
        "what": f"{host} does not answer",
        "since": min(item["since"] for item in items)[:10],
        "affected": _kept(len(items)),
        "to_do": "\n".join([when, *(_line(item) for item in items)]),
        "who": "nobody",
        "day": max(item["last_failed"] for item in items)[:10],
        "sources": [item["source"] for item in items],
    }
