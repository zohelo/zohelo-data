"""Scenario check of FETCH-001: one way to ask a publisher.

Written by the architect before the code. It uses the names of ingestion/to_landing/patterns/http.py agreed in
.assembly/agreed/. The servers and the clock are those of ops/proof/publisher.py, so nobody waits. What stands there and
in the issue, and here in addition:

    a pause we choose      about 5, 10, 20 ... seconds, at most 60, times a random number from 0.75 to 1.25
    Retry-After            whole seconds; the pause is never shorter than asked. Anything else than whole seconds counts
                           as if it was not there. More than 600 seconds end the run with
                           "the publisher asks to wait 11 minutes" (whole minutes, rounded up)
    the speed              between two requests of ask(), also when it tries again; the first one does not wait
    the error              names the address with its parameters, as it was asked for
"""

from __future__ import annotations

from collections.abc import Callable
import importlib
from typing import Any

import requests

from ops.proof.cases import Cases
from ops.proof.publisher import Publisher, answer

PROVES = ["ingestion/to_landing/patterns/http.py"]
URL = "https://x.example/a.csv"
GOOD = answer(200, b"a;b")


def http() -> Any:
    """The program under proof."""
    return importlib.import_module("ingestion.to_landing.patterns.http")


def asked(answers: list[Any], say: Callable[[Publisher, str], str], **options: Any) -> str:
    """What `say` makes of the requests and of the end: the body of the answer, or "failed: <text>"."""
    with Publisher({URL: answers}) as publisher:
        try:
            end = http().ask(URL, **options).content.decode()
        except http().PublisherError as fault:
            end = f'failed: "{fault}"'
        return say(publisher, end)


def growing() -> str:
    """Three times 503, asked for in 20 runs: the pauses lie in their bounds and are not always the same."""
    runs: list[list[float]] = []

    def say(publisher: Publisher, end: str) -> str:
        runs.append(publisher.pauses())
        return f"{len(publisher.asked)} tries, {end}"

    ends = {asked([answer(503), answer(503), answer(503), GOOD], say) for _ in range(20)}
    if ends != {"4 tries, a;b"}:
        return str(ends)
    outside = [
        run for run in runs if not all(0.75 * n <= p <= 1.25 * n + 0.5 for p, n in zip(run, (5, 10, 20), strict=False))
    ]
    if outside:
        return f"pauses {outside[0]}"
    firsts = {run[0] for run in runs}
    if len(firsts) < 5 or max(firsts) - min(firsts) < 0.5:
        return f"not at random: {sorted(firsts)}"
    return "4 tries, pauses about 5, 10 and 20 seconds, each changed by up to 25 percent at random"


def pause(status: int, asked_for: str) -> str:
    """The pause before the next try after one answer with Retry-After."""

    def say(publisher: Publisher, end: str) -> str:
        if end != "a;b":
            return f"{end}, {len(publisher.asked)} try"
        found = publisher.pauses()[0]
        return f"pause {asked_for} s" if float(asked_for) <= found <= float(asked_for) + 1 else f"pause {found}"

    return asked([answer(status, Retry_After=asked_for), GOOD], say)


def no_seconds() -> str:
    """Retry-After holds a date: our own pause is made."""

    def say(publisher: Publisher, end: str) -> str:
        return "own pause" if end == "a;b" and 3.75 <= publisher.pauses()[0] <= 6.75 else f"{end} {publisher.pauses()}"

    return asked([answer(503, Retry_After="Sun, 27 Dec 2026 12:00:00 GMT"), GOOD], say)


def tries(*answers: Any, **options: Any) -> str:
    """The number of tries and the end."""
    return asked(list(answers), lambda publisher, end: f"{end}, {len(publisher.asked)}", **options)


def speed(rate: float | None, seconds: float) -> str:
    """The seconds between 10 requests at this speed; None is the common one."""
    options = {} if rate is None else {"requests_per_second": rate}
    with Publisher({URL: [GOOD]}) as publisher:
        for _ in range(10):
            http().ask(URL, **options)
        taken = sum(publisher.pauses())
    return "4.5 s or more" if seconds == 4.5 <= taken < 5 else f"{taken:.1f} s"


def sent() -> str:
    """What one request carries when the caller says nothing about it."""
    with Publisher({URL: [GOOD]}) as publisher:
        http().ask(URL, headers={"X-Own": "1"})
        one = publisher.asked[0]
    return f"{one.headers.get('User-Agent')} {one.timeout} {one.verify is not False} {one.headers.get('X-Own')}"


def main() -> int:
    """Four scenarios of FETCH-001 and more of the other two."""
    cases = Cases()
    broken = requests.ConnectionError("reset by peer")
    cases.same(
        "S-FETCH-001-1",
        "503, 503, 503, 200",
        found=growing,
        expected="4 tries, pauses about 5, 10 and 20 seconds, each changed by up to 25 percent at random",
    )
    cases.same("S-FETCH-001-1", "a broken connection", found=lambda: tries(broken, GOOD), expected="a;b, 2")
    cases.same("S-FETCH-001-1", "too slow", found=lambda: tries(requests.Timeout("slow"), GOOD), expected="a;b, 2")
    cases.same(
        "S-FETCH-001-1",
        "our name, the time limits and what the caller adds",
        found=sent,
        expected=(
            "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform) (30, 300) True 1"
        ),
    )
    cases.same("S-FETCH-001-2", "Retry-After: 120", found=lambda: pause(429, "120"), expected="pause 120 s")
    cases.same("S-FETCH-001-2", "a date in Retry-After", found=no_seconds, expected="own pause")
    refused = 'failed: "the publisher asks to wait 11 minutes", 1 try'
    cases.same("S-FETCH-001-3", "Retry-After: 601", found=lambda: pause(503, "601"), expected=refused)
    cases.same("S-FETCH-001-3", "Retry-After: 600", found=lambda: pause(429, "600"), expected="pause 600 s")
    said = '"https://x.example/a.csv answered 500, 4 tries"'
    for status in (500, 429, 502, 504):
        cases.same(
            "S-FETCH-001-4",
            f"always {status}",
            found=lambda status=status: tries(answer(status)),
            expected=f"failed: {said.replace('500', str(status))}, 4",
        )
    cases.same(
        "S-FETCH-001-4",
        "a connection that always breaks names the address and the tries",
        found=lambda: "named" if all(w in tries(broken) for w in ("failed", URL, "4 tries", ", 4")) else tries(broken),
        expected="named",
    )
    cases.same("S-FETCH-001-5", "2 a second", found=lambda: speed(2.0, 4.5), expected="4.5 s or more")
    cases.same("S-FETCH-001-5", "the common speed", found=lambda: speed(None, 4.5), expected="4.5 s or more")
    cases.same("S-FETCH-001-5", "1 in 4 seconds", found=lambda: speed(0.25, 36), expected="36.0 s")
    for status in (404, 403, 400):
        cases.same(
            "S-FETCH-001-6",
            str(status),
            found=lambda status=status: tries(answer(status), GOOD).replace(", 1", ", 1 try"),
            expected=f'failed: "{URL} answered {status}", 1 try',
        )
    cases.same("S-FETCH-001-6", "304 is an answer", found=lambda: tries(answer(304), GOOD), expected=", 1")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
