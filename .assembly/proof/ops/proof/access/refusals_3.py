"""Scenario check of ACCESS-019: every address of the portal refuses who has no valid pass.

Written by the architect before the code. The parts of ops/access/refusals.py:

    PORTAL = "https://data.zohelo.com"
    ADDRESSES: the list below, as it stands. It also holds the addresses that later issues add, so that they need no
        change here; the door stands before every address, also before one that does not exist yet.
    refusals(addresses, portal=PORTAL) -> list[str]
        Asks each address three times with requests.get(..., allow_redirects=False, timeout=...): without a pass, with
        an old one and with one for something else. Gives "<address> is open" once for each address that did not refuse
        every time, and prints "<n> requests, <m> refusals".
    main() -> int      asks ADDRESSES. For an open address it prints "failed: <address> is open" and raises an alert
        with the cause "access:<address>" for the maintainer; the alert of an address that refuses is closed. Ends with
        1 when one is open, else 0.
    unproven(root) -> list[str]   "<address> is not proven" for every address of the server that is not in ADDRESSES
    check() -> int     prints "refused: " before each text of unproven() and ends with 1, or ends with 0

A pass goes into the header "Cf-Access-Jwt-Assertion". It is made up here, nobody signs it: three parts divided by dots,
the first two are base64url of JSON (without "="). The old one has "exp" in the past, the other one "exp" in the future
and "aud" ["something-else"]. It is refused: 401, 403, or a way to the sign-in, which is 302 with a "Location" on a host
that ends with ".cloudflareaccess.com". Every other answer means that the address is open.

The addresses of the server are found in two places under root:
  portal/app/functions/**/*.js   the path without ".js" is the address ("api/health.js" is "/api/health"); a name in
        brackets counts as "x" ("api/programs/[action].js" is "/api/programs/x"); a file whose name begins with "_" or
        with "[[" is no address
  portal/worker/src/**/*.js      pathname==="<text>" and pathname.startsWith("<text>"), with "/api" before the text

ops/access/steps.yaml starts main twice, as access.refusals after a deploy and as access.refusals_daily daily, and check
as access.addresses with "when: a pull request". ops/access/__init__.py holds one line that says what the folder is for.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.parts import Alerts, alerts, step

PROVES = ["ops/access/refusals.py", "ops/access/steps.yaml", "portal/app/functions/*", "portal/worker/src/*"]
STEPS = "ops/access/steps.yaml"


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.access.refusals")


def unproven(files: dict[str, str]) -> list[str]:
    """What the check says about a server made of these files."""
    with tempfile.TemporaryDirectory() as folder:
        for name, text in files.items():
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return sorted(program().unproven(Path(folder)))


def checked(found: list[str]) -> str:
    """What the check prints and how it ends when these addresses are not proven."""
    printed = io.StringIO()
    with mock.patch.object(program(), "unproven", lambda *_: found), contextlib.redirect_stdout(printed):
        ended = program().check()
    return f"{printed.getvalue().strip()}, {ended}"


def scenarios(cases: Cases, noted: Alerts) -> None:
    """All scenarios of ACCESS-019."""

    three = "S-ACCESS-019-3"
    server = "portal/worker/src/index.js"
    pages = "portal/app/functions/"
    known = {f"{pages}_middleware.js": "", f"{pages}api/[[path]].js": "", f"{pages}api/health.js": ""}
    cases.same(three, "known addresses", found=lambda: unproven(known), expected=[])
    new = {**known, f"{pages}api/new.js": "", f"{pages}api/programs/[action].js": ""}
    cases.same(three, "a new file", found=lambda: unproven(new), expected=["/api/new is not proven"])
    text = 'if (url.pathname==="/new") {}\nif (url.pathname.startsWith("/more/")) {}\nif (url.pathname==="/health") {}'
    cases.same(
        three,
        "new addresses in the server",
        found=lambda: unproven({server: text}),
        expected=["/api/more/ is not proven", "/api/new is not proven"],
    )
    cases.same(three, "the server of today", found=lambda: program().unproven(Path.cwd()), expected=[])
    cases.same(
        three,
        "the check of a pull request",
        found=lambda: checked(["/api/new is not proven"]),
        expected="refused: /api/new is not proven, 1",
    )
    cases.same(three, "nothing new", found=lambda: checked([]), expected=", 0")
    cases.same(
        three,
        "access.addresses",
        found=lambda: step(STEPS, "access.addresses"),
        expected="ops.access.refusals:check, a pull request",
    )


def main() -> int:
    """Runs them; no alert goes out."""
    cases = Cases()
    with alerts() as noted:
        scenarios(cases, noted)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
