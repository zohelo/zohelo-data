"""Scenario check of FETCH-002: the rules of asking hold for every source, also for one with code of its own.

Written by the architect before the code. enforce() and speed() of ingestion/to_landing/patterns/http.py are agreed in
.assembly/agreed/; the servers and the clock are those of ops/proof/publisher.py. What it relies on besides them:

    where it starts     run.py calls http.enforce(<source>) before every step landing.* of a source; that line comes
                        with OPER-039. The rules of robots.txt stay as they are today
    the time limit      only added when the request has none; one that is stated stays
    our name            only added when the request would leave with the name of the package requests
    the tries           enforce() repeats nothing by itself: a 500 goes back to the program that asked. After 4 requests
                        for one address (with its parameters) that ended with 429, 500, 502, 503, 504 or a broken
                        connection, the next one is not sent and raises PublisherError "<address> answered 500, 4
                        tries". A good answer sets the count of the address to 0. Requests of ask()
                        are counted in the same way
    the speed           holds between all requests of the process, whatever their address
    requests_per_second is a line of ingestion/sources/<source>.yaml, known since OPER-038; SRC-010 wrote 8 into the
                        file of nfz_contracts
"""

from __future__ import annotations

from typing import Any

import requests

from ops.proof.cases import Cases
from ops.proof.publisher import Publisher, answer, rules_of

PROVES = ["ingestion/to_landing/patterns/http.py", "ingestion/to_landing/patterns/bulk_file.py"]
URL = "https://x.example/a.csv"
OWN = "gus_dbw"  # a source with code of its own


def sent(source: str = OWN, **options: Any) -> Any:
    """One plain request of a source, as it left."""
    with Publisher({URL: [answer(200, b"a")]}) as publisher, rules_of(source):
        requests.get(URL, **options)
    return publisher.asked[0]


def name(**options: Any) -> str:
    """The name the publisher reads."""
    return f'User-Agent "{sent(**options).headers["User-Agent"]}"'


def main() -> int:
    """All scenarios of FETCH-002."""
    cases = Cases()
    limit = "timeout (30, 300)"
    cases.same("S-FETCH-002-1", "requests.get(url)", found=lambda: f"timeout {sent().timeout}", expected=limit)
    cases.same("S-FETCH-002-1", "a stated limit", found=lambda: sent(timeout=7).timeout, expected=7)
    ours = 'User-Agent "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"'
    cases.same("S-FETCH-002-2", "no User-Agent", found=name, expected=ours)
    own = {"User-Agent": "zohelo.com"}
    cases.same("S-FETCH-002-2", "a stated name", found=lambda: name(headers=own), expected='User-Agent "zohelo.com"')
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
