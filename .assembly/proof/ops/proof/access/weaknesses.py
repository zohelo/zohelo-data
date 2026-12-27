"""Scenario check of ACCESS-004: known weaknesses have a date.

Written by the architect before the code. The parts of ops/access/weaknesses.py:

    due(severity, found, today) -> str    found and today are "YYYY-MM-DD". "high" and "critical" have 14 days, every
        other word 90: "due in 4 days", "due in 1 day", "due today", "1 day late", "2 days late"
    main() -> int                         reads the weaknesses of REPOS of ops/security_alerts.py with its Api, KINDS
        and describe: /repos/zohelo/<repository>/dependabot/alerts and .../code-scanning/alerts. "created_at" is the
        day it was found, "state" is "open" while it is there. It is asked without "state", so that those that have
        gone come too.
        open      prints "<repository> <name> (<severity>): <due>"
        late      also raises the alert with the cause "weakness:<repository>:<kind>-<number>" for the maintainer,
                  since the day it was due; kind is a key of KINDS
        gone      closes the alert with this cause when "updated_at" is at most 30 days ago
        A list that cannot be read (PermissionError of Api) ends the step with 1 after the others were read, and closes
        nothing of this list. Else it ends with 0.
    The key comes from GH_PROJECT_TOKEN, else GITHUB_TOKEN, as in ops/security_alerts.py.

ops/access/steps.yaml starts main as access.weaknesses with "when: weekly". The page ops/security_alerts.py makes about
each weakness stays as it is.
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta
import importlib
import io
from typing import Any
from unittest import mock

import requests

from ops.proof.cases import Cases
from ops.proof.parts import Alerts, alerts, step, web

PROVES = ["ops/access/weaknesses.py", "ops/access/steps.yaml", "ops/security_alerts.py"]


def day(ago: int) -> str:
    """A time so many days ago, as GitHub writes it."""
    return (datetime.now(UTC) - timedelta(days=ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def weakness(number: int, severity: str, found: int, gone: int | None = None) -> dict[str, Any]:
    """One entry of Dependabot; gone: how many days ago it was repaired."""
    return {
        "number": number,
        "state": "open" if gone is None else "fixed",
        "created_at": day(found),
        "updated_at": day(found if gone is None else gone),
        "security_vulnerability": {"severity": severity},
        "dependency": {"package": {"name": "lodash"}, "manifest_path": "portal/app/package-lock.json"},
        "security_advisory": {"summary": "made up"},
    }


def rule(number: int, severity: str, found: int) -> dict[str, Any]:
    """One entry of code scanning."""
    return {
        "number": number,
        "state": "open",
        "created_at": day(found),
        "updated_at": day(found),
        "rule": {"id": "js/xss", "security_severity_level": severity},
    }


def run(noted: Alerts, entries: list[dict[str, Any]], *, refuse: str = "", scanned: Any = ()) -> tuple[list[str], int]:
    """The step with these entries in zohelo-data and none in the others: what it prints and how it ends."""
    noted.clear()

    def answer(request: requests.PreparedRequest) -> tuple[Any, ...]:
        address = str(request.url)
        if refuse and refuse in address:
            return 403, {"message": "no"}
        found = list(scanned) if "code-scanning" in address else entries
        if "/zohelo/zohelo-data/" not in address:
            found = []
        return 200, [entry for entry in found if "state=open" not in address or entry["state"] == "open"]

    printed = io.StringIO()
    key = mock.patch.dict("os.environ", {"GH_PROJECT_TOKEN": "made-up-word"})
    with web(answer), key, contextlib.redirect_stdout(printed):
        ended = importlib.import_module("ops.access.weaknesses").main()
    return [line for line in printed.getvalue().splitlines() if line.startswith("zohelo")], ended


def told(noted: Alerts, *entry: Any) -> str:
    """The line about one weakness, without its beginning, and "alert" when one is open."""
    lines, _ = run(noted, [weakness(12, *entry)])
    begin = f"zohelo-data lodash ({entry[0]}): "
    if len(lines) != 1 or not lines[0].startswith(begin):
        return str(lines)
    return lines[0].removeprefix(begin) + (", alert" if noted.open else "")


def the_alert(noted: Alerts) -> list[str]:
    """Cause, day since it is late, and who acts, of one weakness that is 3 days late and one that is not."""
    run(noted, [weakness(12, "high", 17), weakness(13, "low", 17)])
    return [f"{call['cause']} {call['since'] == day(3)[:10]} {call['who']}" for call in noted.calls]


def closed(noted: Alerts, *entries: dict[str, Any], **more: Any) -> str:
    """The alerts that the step closes."""
    run(noted, list(entries), **more)
    return "closed" if noted.closed == ["weakness:zohelo-data:dependabot-12"] else f"closed: {noted.closed}"


def scenarios(cases: Cases, noted: Alerts) -> None:
    """All scenarios of ACCESS-004."""

    def due(severity: str, found: str) -> Any:
        return lambda: importlib.import_module("ops.access.weaknesses").due(severity, found, "2026-12-27")

    one = "S-ACCESS-004-1"
    cases.same(one, "high, 10 days", found=lambda: told(noted, "high", 10), expected="due in 4 days")
    for severity, found, words in (
        ("critical", "2026-12-14", "due in 1 day"),
        ("high", "2026-12-13", "due today"),
        ("critical", "2026-12-12", "1 day late"),
        ("high", "2026-12-11", "2 days late"),
        ("medium", "2026-09-28", "due today"),
        ("low", "2026-09-27", "1 day late"),
        ("unknown", "2026-12-26", "due in 89 days"),
    ):
        cases.same(one, f"{severity}, found on {found}", found=due(severity, found), expected=words)
    weekly = "ops.access.weaknesses:main, weekly"
    cases.same(one, "the step", found=lambda: step("ops/access/steps.yaml", "access.weaknesses"), expected=weekly)

    two = "S-ACCESS-004-2"
    cases.same(two, "high, 15 days", found=lambda: told(noted, "high", 15), expected="1 day late, alert")
    cases.same(two, "high, 14 days", found=lambda: told(noted, "high", 14), expected="due today")
    text = ["weakness:zohelo-data:dependabot-12 True maintainer"]
    cases.same(two, "one alert, since the day it was due", found=lambda: the_alert(noted), expected=text)
    code = ["zohelo-data js/xss (high): 1 day late"]
    cases.same(two, "code scanning", found=lambda: run(noted, [], scanned=[rule(3, "high", 15)])[0], expected=code)
    cases.same(two, "its cause", found=lambda: list(noted.open), expected=["weakness:zohelo-data:code-scanning-3"])

    three = "S-ACCESS-004-3"
    cases.same(three, "medium, 91 days", found=lambda: told(noted, "medium", 91), expected="1 day late, alert")
    cases.same(three, "medium, 89 days", found=lambda: told(noted, "medium", 89), expected="due in 1 day")

    four = "S-ACCESS-004-4"
    cases.same(four, "fixed", found=lambda: closed(noted, weakness(12, "high", 40, gone=3)), expected="closed")
    cases.same(
        four, "nothing is printed", found=lambda: run(noted, [weakness(12, "high", 40, gone=3)]), expected=([], 0)
    )
    old = weakness(12, "high", 90, gone=31)
    cases.same(four, "fixed long ago", found=lambda: closed(noted, old), expected="closed: []")
    cases.same(four, "still there", found=lambda: closed(noted, weakness(12, "high", 40)), expected="closed: []")
    both = [weakness(12, "high", 15)]
    refused = (["zohelo-data lodash (high): 1 day late"], 1)
    cases.same(four, "a list that is refused", found=lambda: run(noted, both, refuse="code-scan"), expected=refused)


def main() -> int:
    """Runs them; no alert goes out."""
    cases = Cases()
    with alerts() as noted:
        scenarios(cases, noted)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
