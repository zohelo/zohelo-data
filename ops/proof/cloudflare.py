"""Stands in for the function `cf` of portal/cloudflare_setup.py: what Cloudflare holds for our portals.

    from ops.proof.cloudflare import Cloudflare, setup

    here = Cloudflare()
    end = setup(here, accounts="a@example.com")     0, or what the setup ended with
    here.writes()                                   ["PATCH /pages/projects/zohelo-data", ...]

`held` holds the rules ("policies"), the applications ("apps") and the ways to sign in; `project` holds the last
settings of the pages, or None when there is no project. `asked` holds every call. A path in `refuse` is answered as the
function does it: it ends the program with a text.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
import sys
from typing import Any
from unittest import mock

ACCOUNT = "/accounts/account-1"
RULE, PORTAL = "zohelo portal sign-in", "zohelo-data-portal"
SETTINGS = {
    "CLOUDFLARE_API_TOKEN": "t",
    "CLOUDFLARE_ACCOUNT_ID": "account-1",
    "PORTAL_SIGNIN_ALLOWED_EMAILS": "owner@example.com",
    "STORAGE_LANDING_BUCKET_NAME": "landing",
    "STORAGE_LAKEHOUSE_BUCKET_NAME": "lake",
    "PROGRAM_KEYS": "",
    "TABLES_READ_TOKEN": "",
}


class Cloudflare:
    """Lists of things with an id, the settings of the pages, and the domain with its record."""

    def __init__(self, project: dict[str, Any] | None = None) -> None:
        self.held: dict[str, list[dict[str, Any]]] = {"policies": [], "apps": [], "identity_providers": []}
        self.project = project
        self.asked: list[tuple[str, str, Any]] = []
        self.refuse: tuple[str, ...] = ()

    def __call__(self, method: str, path: str, body: Any = None, allow_404: bool = False) -> Any:
        short = path.removeprefix(ACCOUNT)
        self.asked.append((method, short, body))
        if any(words in path for words in self.refuse):
            sys.exit(f"{method} {path}: 403 [{{'code': 10000, 'message': 'Authentication error'}}]")
        if short.startswith("/access/organizations"):
            return {"auth_domain": "team.example.cloudflareaccess.com"}
        if short.startswith("/access/"):
            return self._access(method, short.split("/")[2:], body)
        if short.startswith("/pages/projects"):
            return self._pages(method, short, body, allow_404)
        if "/dns_records" in short:
            return [{"id": "r", "type": "CNAME", "content": "zohelo-data.pages.dev", "proxied": True}]
        return [{"id": "zone-1"}]

    def writes(self) -> list[str]:
        """Every call that changes something."""
        return [f"{method} {path}" for method, path, _ in self.asked if method != "GET"]

    def accounts(self) -> list[str]:
        """The accounts in the rule for persons."""
        rule = next(rule for rule in self.held["policies"] if rule["name"] == RULE)
        return [who["email"]["email"] for who in rule["include"]]

    def _access(self, method: str, parts: list[str], body: Any) -> Any:
        things = self.held[parts[0]]
        if method == "GET":
            return [dict(thing) for thing in things]
        if method == "POST" and len(parts) == 1:
            things.append({"id": f"{parts[0]}-{len(things) + 1}", "aud": "application-a", **body})
            return things[-1]
        found = next(thing for thing in things if thing["id"] == parts[1])
        if parts[2:] != ["revoke_tokens"]:
            found.update(body)
        return found

    def _pages(self, method: str, path: str, body: Any, allow_404: bool) -> Any:
        if path.endswith("/domains"):
            return [{"name": "data.zohelo.com", "status": "active"}]
        if method == "GET":
            assert self.project is not None or allow_404, f"{path}: 404"
            return self.project
        self.project = {**(self.project or {}), **body}
        return self.project


def with_rule(*accounts: str, others: int = 0) -> Cloudflare:
    """The portal is online already: its project, the rule with these accounts and its application. `others` more
    applications have the rule too, and one has another rule."""
    here = Cloudflare(project={"name": "zohelo-data"})
    people = [{"email": {"email": account}} for account in accounts]
    here.held["policies"] = [
        {"id": "other-rule", "name": "another rule", "decision": "allow", "include": [{"everyone": {}}]},
        {"id": "rule-1", "name": RULE, "decision": "allow", "include": people},
    ]
    of_rule = [{"id": "rule-1", "precedence": 1}]
    here.held["apps"] = [
        {"id": "app-x", "aud": "x", "name": "another application", "policies": [{"id": "other-rule", "precedence": 1}]},
        {"id": "app-1", "aud": "application-a", "name": PORTAL, "policies": of_rule},
        *({"id": f"app-{n + 2}", "aud": "o", "name": f"portal {n + 2}", "policies": of_rule} for n in range(others)),
    ]
    return here


def setup(
    here: Cloudflare, *, accounts: str = "", online: bool = True, printed: io.StringIO | None = None, **more: str
) -> Any:
    """Runs the setup once: 0, or what it ended with. `online` is the option --switch-dns, which only main gives."""
    names = {**SETTINGS, **more, **({"PORTAL_SIGNIN_ALLOWED_EMAILS": accounts} if accounts else {})}
    sys.modules.pop("portal.cloudflare_setup", None)
    with (
        mock.patch.dict("os.environ", names),
        mock.patch.object(sys, "argv", ["cloudflare_setup.py", *(["--switch-dns"] if online else [])]),
        mock.patch.object(sys, "path", list(sys.path)),
        redirect_stdout(printed or io.StringIO()),
    ):
        program = importlib.import_module("portal.cloudflare_setup")
        with mock.patch.object(program, "cf", here):
            try:
                return program.main() or 0
            except SystemExit as end:
                return end.code or 0


def code(end: Any) -> int:
    """The number that the program ends with: a text counts as 1."""
    return end if isinstance(end, int) else 1
