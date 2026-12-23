"""robots.txt for the sources that read web pages (#3716): ``reads_pages: true`` in ingestion/sources/<source>.yaml.

run.py calls ``enforce()`` before a Landing activity of such a source; every ``requests`` call of the process then
asks the host's robots.txt first and raises ``Disallowed`` for a path it closes to our agent. Rules follow RFC 9309:
the group naming ``zohelo-data``, else ``*``; the longest matching rule wins, ``Allow`` on a tie; ``*`` and ``$`` are
wildcards; a 4xx answer for robots.txt means no rules, a 5xx or 429 answer closes the host."""

from __future__ import annotations

from functools import cache
import re
from urllib.parse import urljoin, urlsplit

import requests

AGENT = "zohelo-data"
MAX_REDIRECTS = 5  # RFC 9309; more count as no robots.txt
_send = requests.Session.send


class Disallowed(RuntimeError):
    """The host's robots.txt closes this path to us."""


def rules(text: str, agent: str = AGENT) -> list[tuple[bool, str]]:
    """The (allow, path pattern) rules of the group that applies to ``agent``."""
    groups: dict[str, list[tuple[bool, str]]] = {}
    names: list[str] = []
    in_rules = True
    for line in text.lstrip("\ufeff").splitlines():
        field, colon, value = line.split("#", 1)[0].partition(":")
        field, value = field.strip().lower(), value.strip()
        if not colon:
            continue
        if field == "user-agent":
            if in_rules:
                names, in_rules = [], False
            names.append(value.lower())
            groups.setdefault(value.lower(), [])
        elif field in ("allow", "disallow"):
            in_rules = True
            if value:
                for name in names:
                    groups[name].append((field == "allow", value))
    return groups.get(agent.lower(), groups.get("*", []))


def allowed(found: list[tuple[bool, str]], url: str) -> bool:
    parts = urlsplit(url)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    best = (-1, True)
    for allow, pattern in found:
        body = pattern.removesuffix("$")
        regex = ".*".join(re.escape(piece) for piece in body.split("*")) + ("$" if pattern.endswith("$") else "")
        if re.match(regex, path):
            best = max(best, (len(pattern), allow))
    return best[1]


@cache
def host_rules(origin: str) -> tuple[tuple[bool, str], ...]:
    """The rules of one origin, read once per process. A connection error is the caller's error."""
    url = f"{origin}/robots.txt"
    with requests.Session() as session:
        # Redirects are followed here, by hand: left to requests, each hop goes back through the checked ``send``,
        # which asks for this same robots.txt again until the stack overflows (mf_jst_budgets, 23 December 2026).
        for _ in range(MAX_REDIRECTS):
            request = requests.Request("GET", url, headers={"User-Agent": f"{AGENT}/1.0"}).prepare()
            response = _send(session, request, timeout=30, allow_redirects=False)
            if not response.is_redirect:
                break
            url = urljoin(url, response.headers["Location"])
    if response.status_code == 429 or response.status_code >= 500:
        return ((False, "/"),)
    if response.status_code >= 300:
        return ()
    return tuple(rules(response.text))


def check(url: str) -> None:
    parts = urlsplit(url)
    if parts.path == "/robots.txt":
        return
    if not allowed(list(host_rules(f"{parts.scheme}://{parts.netloc}")), url):
        raise Disallowed(f"robots.txt closes {url}")


def enforce() -> None:
    """From now on every ``requests`` call of this process is checked, redirects included."""

    def send(session: requests.Session, request: requests.PreparedRequest, **kwargs):
        check(request.url or "")
        return _send(session, request, **kwargs)

    requests.Session.send = send  # type: ignore[method-assign]
