"""Scenario check of OPER-065: the days in a row on which nothing needed a person.

Written by the architect before the code. ops/runs/quiet_days.py is described in
.assembly/agreed/ops/runs/quiet_days.py. The main of ops/runs/health.py puts the answer as "quiet" into
_control/health.json, from the open alerts (ops/alerts/cause.py, of issue OPER-009, so a stand-in here) and the answer
kept before; when the alerts cannot be read, the kept answer stays and a warning says so. An earlier part may have
done all of this already; then the files stay as they are.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
from typing import Any

import requests

from ops.proof.cases import Cases
from ops.proof.github import GitHub
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in

PROVES = ["ops/runs/quiet_days.py", "ops/runs/health.py"]
BEFORE = {"days": 6, "goal": 14, "last_break": "GUS needs a new key", "day": "2026-12-20"}
FILE = "_control/health.json"


def alert(what: str, who: str, since: str = "2026-12-27", number: int = 5) -> dict[str, Any]:
    """One open alert."""
    rest = {"cause": f"source:{number}", "affected": "1 source", "to_do": "write to NBP"}
    return {"what": what, "who": who, "since": since, "number": number, **rest}


ANSWER = alert("NBP needs your answer", "the owner")
HOLD = alert("stat.example does not answer", "nobody")


def count(alerts: list[dict[str, Any]], before: dict[str, Any] | None, *days: str) -> dict[str, Any]:
    """The answer after the state was made on each of these days."""
    made = importlib.import_module("ops.runs.quiet_days").quiet_days
    kept = before
    for day in days:
        kept = made(alerts, kept, f"2026-12-{day}")
    return dict(kept or {})


def kept(alerts: list[dict[str, Any]] | None, before: dict[str, Any] | None = BEFORE) -> str:
    """What the file holds after the state of 2026-12-27 was made; None: the alerts cannot be read."""

    def open_alerts() -> list[dict[str, Any]]:
        if alerts is None:
            raise requests.HTTPError("403 refused")
        return alerts

    old = {"made": "2026-12-26T14:47Z", "newest_record": "", "sources": [], **({"quiet": before} if before else {})}
    printed = io.StringIO()
    with GitHub(), Memory({FILE: old}) as store, stand_in("ops.alerts.cause", open_alerts=open_alerts):
        with redirect_stdout(printed):
            code = importlib.reload(importlib.import_module("ops.runs.health")).main("2026-12-27T14:47Z")
        found = store.json(FILE)
    words = f"days {found['quiet']['days']}, {found['quiet']['last_break']}, made {found['made']}"
    return words + (", warned" if "[warning]" in printed.getvalue() else "") + (f", ended {code}" if code else "")


def main() -> int:
    """All scenarios of OPER-065."""
    cases = Cases()
    alert("GUS needs a new key", "maintainer", since="2026-12-24", number=4)
    cases.same(
        "S-OPER-065-3",
        "publisher on hold, nobody acts",
        found=lambda: f"days {count([HOLD], BEFORE, '27', '28')['days']}",
        expected="days 8",
    )
    cases.same(
        "S-OPER-065-3",
        "the alerts cannot be read",
        found=lambda: kept(None),
        expected="days 6, GUS needs a new key, made 2026-12-27T14:47Z, warned",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
