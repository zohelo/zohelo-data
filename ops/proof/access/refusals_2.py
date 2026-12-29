"""Scenario check of ACCESS-018: every address of the portal refuses who has no valid pass.

Written by the architect before the code. The parts of ops/access/refusals.py:

    PORTAL = "https://data.zohelo.com"
    ADDRESSES: at least the list of ACCESS-002. An issue that adds an address to the server adds it here too; the door
        stands before every address, also before one that does not exist yet.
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

import base64
import contextlib
import importlib
import io
import json
import time
from typing import Any

import requests

from ops.proof.cases import Cases
from ops.proof.parts import Alerts, alerts, web

PROVES = ["ops/access/refusals.py", "ops/access/steps.yaml", "portal/app/functions/*", "portal/worker/src/*"]


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.access.refusals")


def kind(request: requests.PreparedRequest) -> str:
    """Which wrong way this request is: "none", "old" or "other"."""
    text = request.headers.get("Cf-Access-Jwt-Assertion")
    if not text:
        return "none"
    parts = text.split(".")
    claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    if len(parts) != 3 or "=" in text:
        return "no pass"
    if claims["exp"] < time.time():
        return "old"
    return "other" if claims.get("aud") == ["something-else"] else "no pass"


def answered(*answer: Any, way: str = "none") -> list[str]:
    """What is said about two addresses when one gives this answer for one way of asking."""

    def give(request: requests.PreparedRequest) -> tuple[Any, ...]:
        return answer if str(request.url).endswith("/api/x") and kind(request) == way else (401, "")

    with web(give), contextlib.redirect_stdout(io.StringIO()):
        return list(program().refusals(["/", "/api/x"]))


def whole(noted: Alerts, status: int) -> str:
    """The step as it is started: what it prints about the open address, the alert, the end."""
    noted.clear()
    printed = io.StringIO()
    answer = web(lambda r: (status if str(r.url).endswith("/api/x") else 401, ""))
    with answer as asked, contextlib.redirect_stdout(printed):
        ended = program().main()
    lines = [line for line in printed.getvalue().splitlines() if line.startswith("failed")]
    who = [call["who"] for call in noted.calls]
    closed = len(set(noted.closed))
    said = "; ".join(lines) or "no fault"
    return f"{said}, {len(asked)} requests, open {list(noted.open)} {who}, closed {closed}, {ended}"


def scenarios(cases: Cases, noted: Alerts) -> None:
    """All scenarios of ACCESS-018."""

    two = "S-ACCESS-018-2"
    fault = "failed: /api/x is open"
    count = len(program().ADDRESSES)
    after = f"{3 * count} requests, open ['access:/api/x'] ['maintainer'], closed {count - 1}, 1"
    cases.same(two, "/api/x answers 200", found=lambda: whole(noted, 200), expected=f"{fault}, {after}")
    for way in ("none", "old", "other"):
        cases.same(two, f"open for: {way}", found=lambda w=way: answered(200, "", way=w), expected=["/api/x is open"])
    cases.same(two, "not found is no refusal", found=lambda: answered(404, ""), expected=["/api/x is open"])
    elsewhere = {"Location": "https://data.zohelo.com/other?next=team.cloudflareaccess.com"}
    cases.same(two, "a way to another page", found=lambda: answered(302, "", elsewhere), expected=["/api/x is open"])


def main() -> int:
    """Runs them; no alert goes out."""
    cases = Cases()
    with alerts() as noted:
        scenarios(cases, noted)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
