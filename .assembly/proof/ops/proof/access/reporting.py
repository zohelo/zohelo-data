"""Scenario check of ACCESS-015: a daily look whether a weakness can be reported in private.

Written by the architect before the code. The function look() of ops/access/reporting.py asks GitHub with the package
requests, prints one line and gives 0. A line of ops/access/steps.yaml starts it once a day. The alerts go through
ops/alerts/cause.py; a stand-in keeps them here. Without an answer the line holds "private reports: not known".
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
import json
from pathlib import Path
from typing import Any
from unittest import mock

import requests
import yaml

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in

PROVES = ["ops/access/reporting.py", "ops/access/steps.yaml"]
ADDRESS = "https://api.github.com/repos/zohelo/zohelo-data/private-vulnerability-reporting"
PLACE = "ops.access.reporting:look"


class Look:
    """One start of the step for this answer of GitHub: a JSON or, as a number, a status."""

    def __init__(self, answer: dict[str, bool] | int) -> None:
        self.tries: list[str] = []
        self.alerts: list[str] = []
        self.words = ""
        printed = io.StringIO()

        def request(_: Any, method: str, url: str, **__: Any) -> requests.Response:
            self.tries.append(f"{method} {url}")
            given = requests.Response()
            given.status_code = answer if isinstance(answer, int) else 200
            given._content = b"{}" if isinstance(answer, int) else json.dumps(answer).encode()
            return given

        def raise_alert(cause: str, *words: Any, **more: Any) -> None:
            self.alerts.append(f"opens {cause}")
            self.words = " | ".join(str(word) for word in [*words, *more.values()])

        def close_alert(cause: str, *_: Any, **__: Any) -> None:
            self.alerts.append(f"closes {cause}")

        with (
            mock.patch.object(requests.sessions.Session, "request", request),
            mock.patch("time.sleep"),
            stand_in("ops.alerts.cause", raise_alert=raise_alert, close_alert=close_alert),
            redirect_stdout(printed),
        ):
            self.code = importlib.import_module("ops.access.reporting").look() or 0
        self.said = printed.getvalue()


def off() -> str:
    """The way is switched off."""
    look = Look({"enabled": False})
    steps = ("Settings", "Advanced Security", "Private vulnerability reporting", "Enable", "the owner")
    lacks = [word for word in steps if word not in look.words]
    return f"{', '.join(look.alerts)}; lacks {lacks}; code {look.code}"


def no_answer() -> str:
    """GitHub answers 503 each time."""
    look = Look(503)
    said = "private reports: not known" if "private reports: not known" in look.said else look.said
    return f"{said}; {len(look.tries)} tries, alerts {look.alerts}, code {look.code}"


def on() -> str:
    """The way is open."""
    look = Look({"enabled": True})
    return f"{', '.join(look.tries)}: {', '.join(look.alerts)}, code {look.code}"


def line() -> str:
    """The step that starts it."""
    steps = yaml.safe_load(Path("ops/access/steps.yaml").read_text(encoding="utf-8"))
    return ", ".join(str(step.get("when")) for step in steps.values() if step.get("run") == PLACE) or "no step"


def main() -> int:
    """All scenarios of ACCESS-015."""
    cases = Cases()
    one = "S-ACCESS-015-1"
    cases.same(one, '{"enabled": false}', found=off, expected="opens security:reporting; lacks []; code 0")
    cases.same(one, "its step", found=line, expected="daily")
    cases.same(
        "S-ACCESS-015-2", '{"enabled": true}', found=on, expected=f"GET {ADDRESS}: closes security:reporting, code 0"
    )
    cases.same(
        "S-ACCESS-015-3",
        "status 503 three times",
        found=no_answer,
        expected="private reports: not known; 3 tries, alerts [], code 0",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
