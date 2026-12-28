"""Scenario check of OPER-009: one open alert per cause, in plain words.

Written by the architect before the code. ops/alerts/cause.py is described in .assembly/agreed/ops/alerts/cause.py. The
text of an alert has its four parts in plain words; days are written "24 Dec". A second look on the same day adds
nothing.
"""

from __future__ import annotations

import importlib
import json
import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.github import HOME, GitHub

PROVES = ["ops/alerts/cause.py"]
GIVEN = ("access:/api/x", "NBP needs your answer", "2026-12-24", "1 source keeps its last data", "write to NBP")


def cause() -> Any:
    """The module of the issue."""
    return importlib.import_module("ops.alerts.cause")


def raised(who: str) -> str:
    """The text of an alert."""
    with GitHub() as github:
        cause().raise_alert(*GIVEN, who)
        return " ".join(github.text(github.open_issues()[0]).split())


def again(*days: str) -> str:
    """The issues that were ever opened for one cause, and what was added to the open one."""
    with GitHub() as github:
        for day in ("2026-12-24", *days):
            cause().raise_alert(*GIVEN, "the owner", day)
        [issue] = github.issues
        added = github.comments.get(issue["number"], [])
        named = [day for day in ("24", "31") if f"{day} Dec" in github.text(issue)]
        return f"{len(github.issues)} issue, {len(named)} dates, {len(added)} added"


def two() -> str:
    """Two causes have two alerts."""
    with GitHub() as github:
        cause().raise_alert(*GIVEN)
        cause().raise_alert("rule:x", *GIVEN[1:])
        labels = {label["name"] for issue in github.open_issues() for label in issue["labels"]}
        return f"{len(github.open_issues())} open, labels {sorted(labels)}"


def without_key(address: str) -> str:
    """The address as it stands in everything that is sent to GitHub."""
    with GitHub() as github:
        cause().raise_alert("rule:x", f"{address} is empty", "2026-12-24", f"{address}", f"open {address}")
        sent = json.dumps(github.sent)
    found = {part.rstrip(".,;") for part in re.findall(r"https://x\.example[^\s\"|)>\\]*", sent)}
    return ", ".join(sorted(found))


def refused() -> str:
    """GitHub refuses to open the alert."""
    with GitHub() as github:
        github.answers[f"POST {HOME}/issues"] = 403
        try:
            cause().raise_alert(*GIVEN)
        except Exception as error:
            return type(error).__name__
    return "nothing said"


def main() -> int:
    """All scenarios of OPER-009."""
    cases = Cases()
    two_, four, five = (f"S-OPER-009-{n}" for n in (2, 4, 5))
    cases.same(two_, "a week later", found=lambda: again("2026-12-31"), expected="1 issue, 2 dates, 1 added")
    twice = ("2026-12-24", "2026-12-31", "2026-12-31")
    cases.same(two_, "looked at twice", found=lambda: again(*twice), expected="1 issue, 2 dates, 1 added")
    cases.same(two_, "another cause", found=two, expected="2 open, labels ['alert']")
    for who, words in (
        ("the owner", "The owner has to act: write to NBP."),
        ("maintainer", "The maintainer has to act: write to NBP."),
        ("nobody", "Nobody has to act; write to NBP."),
    ):
        whole = f"NBP needs your answer since 24 Dec. 1 source keeps its last data. {words}"
        cases.same(
            four,
            f"who: {who}",
            found=lambda who=who, whole=whole: whole if whole in raised(who) else raised(who),
            expected=whole,
        )
    for address, hidden in (
        ("https://x.example/a?key=abc123", "https://x.example/a?key=***"),
        ("https://x.example/a?page=2&api_key=abc123", "https://x.example/a?page=2&api_key=***"),
        ("https://x.example/a?token=abc123&page=2", "https://x.example/a?token=***&page=2"),
    ):
        cases.same(five, address, found=lambda a=address: without_key(a), expected=hidden)
    cases.same(four, "GitHub refuses", found=refused, expected="HTTPError")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
