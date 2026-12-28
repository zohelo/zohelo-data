"""Scenario check of ACCESS-025: refused sign-ins are counted once a day.

Written by the architect before the code. `python -m ops.access.sign_ins` starts main() of ops/access/sign_ins.py, which
reads PLATFORM_DEPLOY_TOKEN and PLATFORM_ACCOUNT_ID, asks Cloudflare with the package requests and gives 0. The alerts
go through ops/alerts/cause.py; a stand-in keeps them here. An entry of the record of sign-ins looks as ENTRY below. The
number of an application is its field "id".
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import redirect_stdout
import importlib
import io
import os
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.github import GitHub
from ops.proof.stand_in import stand_in

PROVES = ["ops/access/sign_ins.py"]
ACCESS = "GET https://api.cloudflare.com/client/v4/accounts/account-1/access"
KEYS = {"PLATFORM_DEPLOY_TOKEN": "made-up-word", "PLATFORM_ACCOUNT_ID": "account-1"}
APPS = [{"id": "app-x", "name": "another application"}, {"id": "app-1", "name": "zohelo-data-portal"}]


class Day:
    """One start of the program: what it printed, its alerts and what it asked for."""

    def __init__(self, record: list[dict[str, Any]] | int) -> None:
        self.asked: list[dict[str, Any]] = []
        self.opened: dict[str, str] = {}
        self.closed: list[str] = []
        printed = io.StringIO()
        with GitHub() as web, mock.patch.dict(os.environ, KEYS), self._alerts(), redirect_stdout(printed):
            web.answers[f"{ACCESS}/apps"] = {"success": True, "result": APPS}
            web.answers[f"{ACCESS}/logs/access_requests"] = self._pages(record) if isinstance(record, list) else record
            self.code = importlib.import_module("ops.access.sign_ins").main() or 0
        self.said = printed.getvalue().strip()

    def _alerts(self) -> Any:
        def raise_alert(cause: str, *words: Any, **more: Any) -> None:
            self.opened[cause] = " | ".join(str(word) for word in [*words, *more.values()])

        return stand_in(
            "ops.alerts.cause", raise_alert=raise_alert, close_alert=lambda cause, *_, **__: self.closed.append(cause)
        )

    def _pages(self, record: list[dict[str, Any]]) -> Callable[[dict[str, Any]], Any]:
        def answer(query: dict[str, Any]) -> Any:
            self.asked.append(query)
            size, page = int(query.get("per_page", 25)), int(query.get("page", 1))
            return {"success": True, "result": record[(page - 1) * size : page * size]}

        return answer

    def private(self) -> str:
        """Whether something about a person got out."""
        text = " ".join([self.said, *self.opened, *self.opened.values()])
        return "a person" if any(word in text for word in ("@", "192.0.2.17", "8a1", " pl ")) else "numbers only"


def no_right() -> str:
    """The key may not read the record: nothing is known about refused sign-ins, so their alert stays as it is."""
    day = Day(403)
    words = "the deploy key needs the right Access: Audit Logs Read"
    said = words if words in day.opened.get("sign-in:record", "") else f"{day.opened}"
    return f"{', '.join(day.opened)}: {said}; closed {day.closed}, code {day.code}"


def main() -> int:
    """All scenarios of ACCESS-025."""
    cases = Cases()
    lacks = "sign-in:record: the deploy key needs the right Access: Audit Logs Read; closed [], code 0"
    cases.same("S-ACCESS-025-4", "status 403", found=no_right, expected=lacks)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
