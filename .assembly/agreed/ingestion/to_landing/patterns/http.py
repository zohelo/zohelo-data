"""The one way to ask a publisher (FETCH-001, FETCH-002, FETCH-004, FETCH-005).

Every pause is made with time.sleep(seconds) and every time is read with time.monotonic(), both called through the
module `time`."""

import requests

USER_AGENT = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"
TIMEOUT = (30, 300)
TRIES = 4
LONGEST_PAUSE = 600
REQUESTS_PER_SECOND = 2.0


class PublisherError(RuntimeError):
    """For example "https://x.example/a.csv answered 500, 4 tries" or "the publisher asks to wait 11 minutes"."""


def ask(
    url: str, *, method: str = "GET", requests_per_second: float = REQUESTS_PER_SECOND, **more: object
) -> requests.Response:
    """The answer of the publisher; `more` goes to requests (params, headers, data, json, stream, verify, cert).

    429, 500, 502, 503, 504 and a broken connection are tried again, 304 is an answer, every other answer of 400 and
    more raises PublisherError at once."""


def speed(source: str) -> float:
    """The number in the line `requests_per_second` of ingestion/sources/<source>.yaml, else REQUESTS_PER_SECOND."""


def enforce(source: str) -> None:
    """From now on every request of the package requests in this process follows the rules (FETCH-002); run.py calls it
    before every step landing.* of a source. Called again, it takes the rules of the other source and counts anew."""
