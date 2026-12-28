"""Scenario check of ACCESS-012: refused sign-ins are counted once a day.

Written by the architect before the code. `python -m ops.access.sign_ins` starts main() of ops/access/sign_ins.py, which
reads PLATFORM_DEPLOY_TOKEN and PLATFORM_ACCOUNT_ID, asks Cloudflare with the package requests and gives 0. The alerts
go through ops/alerts/cause.py; a stand-in keeps them here. An entry of the record of sign-ins looks as ENTRY below. The
number of an application is its field "id".
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import redirect_stdout
from datetime import datetime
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
ENTRY = {
    "action": "login",
    "allowed": True,
    "app_domain": "data.zohelo.com",
    "app_uid": "app-1",
    "connection": "onetimepin",
    "country": "pl",
    "created_at": "2026-12-27T14:47:00Z",
    "ip_address": "192.0.2.17",
    "ray_id": "8a1",
    "user_email": "a@example.com",
}


def entries(allowed: int, refused: int, elsewhere: int = 0) -> list[dict[str, Any]]:
    """Sign-ins at the portal, and refused ones at another application."""
    return [
        *({**ENTRY} for _ in range(allowed)),
        *({**ENTRY, "allowed": False} for _ in range(refused)),
        *({**ENTRY, "allowed": False, "app_uid": "app-x"} for _ in range(elsewhere)),
    ]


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


LINE = "sign-ins of the last 24 hours: {} allowed, {} refused"


def says(day: Day, allowed: int, refused: int) -> str:
    """The line with both numbers, or what was printed."""
    line = LINE.format(allowed, refused)
    return line if line in day.said else day.said


def eleven() -> str:
    """7 sign-ins, 11 refused ones, and 5 at another application."""
    day = Day(entries(7, 11, 5))
    return f"{says(day, 7, 11)}; {', '.join(day.opened)}; {day.private()}; code {day.code}"


def who() -> str:
    """The alert is for the owner."""
    return "the owner" if "the owner" in Day(entries(0, 11)).opened.get("sign-in:refused", "") else "somebody else"


def ten() -> str:
    """Ten refused ones are no alert; the record could be read."""
    day = Day(entries(7, 10))
    return f"{says(day, 7, 10)}; opened {sorted(day.opened)}, closed {sorted(day.closed)}"


def two_pages() -> str:
    """1004 entries."""
    day = Day(entries(1004, 0))
    return f"{says(day, 1004, 0)}; {len(day.asked)} requests"


def one_day() -> str:
    """The time that the program asks for."""
    query = Day(entries(1, 0)).asked[0]
    since, until = (datetime.fromisoformat(str(query[name]).replace("%3A", ":")) for name in ("since", "until"))
    return f"{round((until - since).total_seconds() / 3600)} hours, {query['per_page']} on a page"


def main() -> int:
    """All scenarios of ACCESS-012."""
    cases = Cases()
    one = "S-ACCESS-012-1"
    record = "S-ACCESS-012-3"
    words = "sign-ins of the last 24 hours: 7 allowed, 11 refused; sign-in:refused; numbers only; code 0"
    cases.same(one, "23 entries, 5 of another application", found=eleven, expected=words)
    cases.same(one, "who has to act", found=who, expected="the owner")
    good = (
        "sign-ins of the last 24 hours: 7 allowed, 10 refused; opened [], closed ['sign-in:record', 'sign-in:refused']"
    )
    cases.same("S-ACCESS-012-2", "7 allowed, 10 refused", found=ten, expected=good)
    pages = "sign-ins of the last 24 hours: 1004 allowed, 0 refused; 2 requests"
    cases.same(record, "1004 entries", found=two_pages, expected=pages)
    cases.same(record, "what is asked for", found=one_day, expected="24 hours, 1000 on a page")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
