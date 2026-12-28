"""Scenario check of OPER-061: an alert is closed after a good run, and all open ones are listed.

Written by the architect before the code. ops/alerts/cause.py is described in .assembly/agreed/ops/alerts/cause.py. The
text of an alert has its four parts in plain words; days are written "24 Dec". A second look on the same day adds
nothing.
"""

from __future__ import annotations

import importlib
from typing import Any

from ops.proof.cases import Cases
from ops.proof.github import GitHub

PROVES = ["ops/alerts/cause.py"]
GIVEN = ("access:/api/x", "NBP needs your answer", "2026-12-24", "1 source keeps its last data", "write to NBP")


def cause() -> Any:
    """The module of the issue."""
    return importlib.import_module("ops.alerts.cause")


def closed(run: str) -> str:
    """What is left of an alert after a good run with this number or address."""
    with GitHub() as github:
        cause().raise_alert(*GIVEN)
        cause().raise_alert("rule:x", *GIVEN[1:])
        cause().close_alert(GIVEN[0], run)
        cause().close_alert("rule:never-opened")
        ended = [issue for issue in github.issues if issue["state"] == "closed"]
        link = any("/actions/runs/700" in github.text(issue) for issue in ended)
        return f"{len(ended)} closed{', link to the run' if link else ''}, {len(github.open_issues())} open"


def new_one() -> str:
    """A person closes the alert; the next failure opens a new one."""
    with GitHub() as github:
        cause().raise_alert(*GIVEN)
        github.issues[0]["state"] = "closed"
        cause().raise_alert(*GIVEN)
        return f"{len(github.issues)} issues, {len(github.open_issues())} open"


def listed() -> list[Any]:
    """The open alerts, among them one that a person wrote; a closed one and a task are left out."""
    hand = {"title": "Look at the portal", "labels": ["alert"], "number": 8}
    task = {"title": "Look at the plan", "labels": ["task"], "number": 9}
    with GitHub(issues=[hand, task]) as github:
        cause().raise_alert(*GIVEN, "the owner")
        cause().raise_alert("rule:x", *GIVEN[1:])
        cause().close_alert("rule:x")
        number = github.open_issues()[-1]["number"]
        first, second = cause().open_alerts()
        same = second.pop("number") == number
        return [first["cause"], first["what"], second, same]


def ten() -> str:
    """Ten causes, each raised two times."""
    with GitHub():
        for _ in range(2):
            for n in range(10):
                cause().raise_alert(f"table:t{n}", f"table {n} has no rows", *GIVEN[2:])
        found = cause().open_alerts()
    return f"{len(found)} listed, {len({item['cause'] for item in found})} causes"


def main() -> int:
    """All scenarios of OPER-061."""
    cases = Cases()
    done = "1 closed, link to the run, 1 open"
    cases.same("S-OPER-061-3", "the number of the run", found=lambda: closed("700"), expected=done)
    address = "https://github.com/zohelo/zohelo-data/actions/runs/700"
    cases.same("S-OPER-061-3", "its address", found=lambda: closed(address), expected=done)
    cases.same("S-OPER-061-3", "without a run", found=lambda: closed(""), expected="1 closed, 1 open")
    cases.same("S-OPER-061-3", "closed by a person, fails again", found=new_one, expected="2 issues, 1 open")
    names = ("cause", "what", "since", "affected", "to_do", "who")
    entry = dict(zip(names, (*GIVEN, "the owner"), strict=True))
    cases.same("S-OPER-061-6", "the fields", found=listed, expected=["", "Look at the portal", entry, True])
    cases.same("S-OPER-061-6", "10 causes", found=ten, expected="10 listed, 10 causes")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
