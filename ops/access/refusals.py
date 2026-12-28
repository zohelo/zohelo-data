"""Asks every address of the portal without a pass, with an old pass and with one for something else; each must
refuse."""

from __future__ import annotations

import base64
from datetime import date
import json
import time
from typing import Any
from urllib.parse import urlparse

import requests

from ops.alerts import cause

PORTAL = "https://data.zohelo.com"
TIMEOUT_SECONDS = 20
SIGN_IN_HOST = ".cloudflareaccess.com"
ADDRESSES = [
    "/",
    "/index.html",
    "/api/x",
    "/api/health",
    "/api/drive/v3/files",
    "/api/drive/v3/files/x",
    "/api/drive/v3/catalog",
    "/api/published/v1/",
    "/api/r2/object/x",
    "/api/runs",
    "/api/source",
    "/api/speed",
    "/api/cost",
    "/api/table",
    "/api/topics",
    "/api/explorer/links",
    "/api/programs/x",
    "/api/programs/mcp",
]


def _encode(data: dict[str, Any]) -> str:
    """Base64url of the JSON of data, without "=" padding."""
    raw = json.dumps(data, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _ways() -> list[dict[str, str]]:
    """The three wrong ways to ask: without a pass, with an old pass, with one for something else."""
    now = int(time.time())
    header = _encode({"alg": "none"})
    old = ".".join([header, _encode({"exp": now - 3600, "aud": ["data.zohelo.com"]}), "signature"])
    other = ".".join([header, _encode({"exp": now + 3600, "aud": ["something-else"]}), "signature"])
    return [{}, {"Cf-Access-Jwt-Assertion": old}, {"Cf-Access-Jwt-Assertion": other}]


def refused(response: requests.Response) -> bool:
    """True when the answer refuses: 401, 403, or a sign-in on the access host."""
    if response.status_code in (401, 403):
        return True
    location = urlparse(response.headers.get("Location", "")).hostname or ""
    return response.status_code == 302 and location.endswith(SIGN_IN_HOST)


def refusals(addresses: list[str], portal: str = PORTAL) -> list[str]:
    """Asks each address three ways; gives "<address> is open" for each that does not refuse every time."""
    found: list[str] = []
    ways = _ways()
    refusal_count = 0
    for address in addresses:
        answers = [
            refused(requests.get(portal + address, headers=way, allow_redirects=False, timeout=TIMEOUT_SECONDS))
            for way in ways
        ]
        refusal_count += sum(answers)
        if not all(answers):
            found.append(f"{address} is open")
    print(f"{len(addresses) * len(ways)} requests, {refusal_count} refusals")
    return found


def main() -> int:
    """Asks every address of ADDRESSES; an open one is printed and alerted, a refusing one closes its alert."""
    opened = {text.removesuffix(" is open") for text in refusals(ADDRESSES)}
    for address in ADDRESSES:
        if address in opened:
            print(f"failed: {address} is open")
            cause.raise_alert(
                f"access:{address}",
                f"{address} answers without a pass",
                date.today().isoformat(),
                "the data of the portal",
                f"Put {address} behind the sign-in.",
                "maintainer",
            )
        else:
            cause.close_alert(f"access:{address}")
    return 1 if opened else 0
