"""Scenario check of FETCH-004: robots.txt and certificates in one way.

Written by the architect before the code. Certificates are made here and shown by a server on this machine; the other
servers and the clock are those of ops/proof/publisher.py, the kept copies lie in ops/proof/files.py. enforce() is
agreed in .assembly/agreed/ingestion/to_landing/patterns/http.py. What it relies on besides:

    kept certificate    the text INTERMEDIATE of the package ingestion/to_landing/<source>/, as sw_statistics has it
                        today. enforce(<source>) checks every request of the process with the roots of the package
                        certifi and this certificate, also the one for robots.txt
    a wrong certificate raises PublisherError "<address>: certificate not trusted" at the first try, in ask() and in
                        every other request after enforce()
    verify=False        raises PublisherError "certificate checks are never switched off" before anything leaves: in
                        ask(), after enforce() in every request, and when it is set in a session
    a copy              _control/robots/<host>.json in the bucket of the lakehouse: {"host", "read", "status", "text"},
                        "read" is the time as "2026-12-27T12:00:00Z". It is used until it is 24 hours old. Only an
                        answer that counts (not 429 and not 500 or more) is kept
    no storage          robots.txt is then asked for as if there was no copy, and the run goes on
"""

from __future__ import annotations

import requests

from ops.proof.cases import Cases
from ops.proof.worlds.fetching_robots import kept_certificate, other_roots, robots_of, wrong

PROVES = [
    "ingestion/common/robots.py",
    "ingestion/to_landing/patterns/http.py",
    "ingestion/to_landing/sw_statistics/__init__.py",
]


def main() -> int:
    """All scenarios of FETCH-004."""
    cases = Cases()
    cases.same("S-FETCH-004-1", "sw_statistics", found=kept_certificate, expected="rules read, no certificate error")
    cases.same("S-FETCH-004-1", "the other roots", found=other_roots, expected="ordinary True, kept True")
    failed = "failed: certificate not trusted"
    for words, ask in {
        "self-made certificate, a file": requests.get,
        "self-made certificate, robots.txt": lambda url: robots_of(f"{url}/a"),
    }.items():
        cases.same("S-FETCH-004-2", words, found=lambda ask=ask: wrong(ask), expected=failed)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
