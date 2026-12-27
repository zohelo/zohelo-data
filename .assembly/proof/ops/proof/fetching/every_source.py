"""Scenario check of FETCH-002: the rules of asking hold for every source, also for one with code of its own.

Written by the architect before the code. enforce() and speed() of ingestion/to_landing/patterns/http.py are agreed in
.assembly/agreed/; the servers and the clock are those of ops/proof/publisher.py. What it relies on besides them:

    where it starts     run.py calls http.enforce(<source>) before every step landing.* of a source. The rules of
                        robots.txt for the sources with "reads_pages: true" stay as they are today
    the time limit      only added when the request has none; one that is stated stays
    our name            only added when the request would leave with the name of the package requests
    the tries           enforce() repeats nothing by itself: a 500 goes back to the program that asked. After 4 requests
                        for one address (with its parameters) that ended with 429, 500, 502, 503, 504 or a broken
                        connection, the next one is not sent and raises PublisherError "<address> answered 500, 4
                        tries". A good answer sets the count of the address to 0. Requests of ask()
                        are counted in the same way
    the speed           holds between all requests of the process, whatever their address
    requests_per_second is a new line on the first level of ingestion/sources/<source>.yaml, a number above 0; the
                        check of the source files (config_problems of run.py) names the source when it is anything else.
                        nfz_contracts gets the line with 8
"""

from __future__ import annotations

import contextlib
import io
from typing import Any
from unittest import mock

import requests

from ops.proof.cases import Cases
from ops.proof.files import Files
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


def loop(answers: list[Any], tries: int = 5, url: str = URL) -> str:
    """A source that tries again by itself."""
    with Publisher({URL: answers, f"{URL}?page=2": answers}) as publisher, rules_of(OWN):
        end = ""
        for _ in range(tries):
            try:
                end = str(requests.get(url).status_code)
            except (requests.RequestException, RuntimeError) as fault:
                end = str(fault)
        many = len(publisher.asked)
    return f"{many} requests, {end}"


def recovers() -> str:
    """Three bad answers, a good one, then three bad ones again: nothing is held back."""
    bad = [answer(500)] * 3
    return loop([*bad, answer(200), *bad, answer(200)], tries=8)


def two_addresses() -> str:
    """Pages of one address are counted one by one."""
    with Publisher({URL: [answer(500)], f"{URL}?page=2": [answer(500)]}) as publisher, rules_of(OWN):
        for page in (None, {"page": 2}):
            for _ in range(4):
                requests.get(URL, params=page)
    return f"{len(publisher.asked)} requests"


def with_ask() -> str:
    """ask() in a process with the rules: 4 tries, not 16, and none after them."""
    from ingestion.to_landing.patterns import http

    with Publisher({URL: [answer(500)]}) as publisher, rules_of(OWN):
        for _ in range(2):
            with contextlib.suppress(http.PublisherError):
                http.ask(URL)
    return f"{len(publisher.asked)} requests"


def again() -> str:
    """A second run in the same process counts anew."""
    with Publisher({URL: [answer(500)]}) as publisher:
        for _ in range(2):
            with rules_of(OWN), contextlib.suppress(RuntimeError):
                for _ in range(5):
                    requests.get(URL)
    return f"{len(publisher.asked)} requests"


def pause(source: str) -> float:
    """The shortest time between two requests to different addresses."""
    others = [f"https://{host}.example/" for host in "abc"]
    with Publisher({url: [answer(200)] for url in others}) as publisher, rules_of(source):
        for url in others:
            requests.get(url)
    return min(publisher.pauses())


def started() -> str:
    """The rules are there when run.py starts a step of a source with code of its own."""
    from ingestion.common import catalog_budget
    from ingestion.to_landing import gus_dbw
    import run

    def step(_: Any) -> int:
        requests.get(URL)
        return 0

    printed = io.StringIO()
    with (
        Files(),
        Publisher({URL: [answer(200)]}) as publisher,
        mock.patch.object(requests.Session, "send", requests.Session.send),
        mock.patch.dict(gus_dbw.ACTIVITIES, {"landing.extract": step}),
        mock.patch.object(catalog_budget, "guard", lambda *_: True),
        contextlib.redirect_stdout(printed),
    ):
        code = run.main(["activity", "--source", OWN, "--activity", "landing.extract"])
    return f"{code} {publisher.asked[0].timeout}"


def speeds() -> str:
    """Every source: the line of its file, or the common speed."""
    from ingestion.common.r2 import sources
    from ingestion.to_landing.patterns import http

    wrong, others = [], 0
    for source, declared in sources().items():
        stated = (declared or {}).get("requests_per_second")
        others += stated is None
        if http.speed(source) != (2.0 if stated is None else stated):
            wrong.append(source)
    if wrong or not others:
        return f"wrong: {wrong}"
    return f"{http.speed('nfz_contracts'):g}; all others without a line: 2"


def refused(value: Any) -> str:
    """What the check of the source files says about this line in a good file."""
    import run

    config = run.load_config()
    source = config["sources"][OWN] = {**config["sources"][OWN], "requests_per_second": value}
    found = [text for text in run.config_problems(config) if "requests_per_second" in text]
    return "refused" if len(found) == 1 and found[0].startswith(OWN) else f"{source['requests_per_second']}: {found}"


def main() -> int:
    """All scenarios of FETCH-002."""
    cases = Cases()
    limit = "timeout (30, 300)"
    cases.same("S-FETCH-002-1", "requests.get(url)", found=lambda: f"timeout {sent().timeout}", expected=limit)
    cases.same("S-FETCH-002-1", "a stated limit", found=lambda: sent(timeout=7).timeout, expected=7)
    cases.same("S-FETCH-002-1", "a step started by run.py", found=started, expected="0 (30, 300)")
    ours = 'User-Agent "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"'
    cases.same("S-FETCH-002-2", "no User-Agent", found=name, expected=ours)
    own = {"User-Agent": "zohelo.com"}
    cases.same("S-FETCH-002-2", "a stated name", found=lambda: name(headers=own), expected='User-Agent "zohelo.com"')
    ended = f"4 requests, {URL} answered 500, 4 tries"
    cases.same("S-FETCH-002-3", "own loop of 5 tries", found=lambda: loop([answer(500)]), expected=ended)
    broken = requests.ConnectionError("down")
    cases.same("S-FETCH-002-3", "no answer", found=lambda: loop([broken])[:10], expected="4 requests")
    cases.same("S-FETCH-002-3", "404 is an answer", found=lambda: loop([answer(404)]), expected="5 requests, 404")
    cases.same("S-FETCH-002-3", "good in between", found=recovers, expected="8 requests, 200")
    cases.same("S-FETCH-002-3", "two pages", found=two_addresses, expected="8 requests")
    cases.same("S-FETCH-002-3", "ask()", found=with_ask, expected="4 requests")
    cases.same("S-FETCH-002-3", "the next run", found=again, expected="8 requests")
    stated = "8; all others without a line: 2"
    cases.same("S-FETCH-002-4", "nfz_contracts: requests_per_second 8", found=speeds, expected=stated)
    cases.same("S-FETCH-002-4", "the common speed", found=lambda: pause(OWN), expected=0.5)
    cases.same("S-FETCH-002-4", "the speed of nfz_contracts", found=lambda: pause("nfz_contracts"), expected=0.125)
    for value in (0, -1, "fast", True):
        cases.same(
            "S-FETCH-002-4", f"requests_per_second {value}", found=lambda v=value: refused(v), expected="refused"
        )
    cases.same("S-FETCH-002-4", "a good line", found=lambda: refused(0.5), expected="0.5: []")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
