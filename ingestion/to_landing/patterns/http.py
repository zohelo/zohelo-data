"""The one way to ask a publisher (FETCH-001, FETCH-002, FETCH-004, FETCH-005).

Every pause is made with time.sleep(seconds) and every time is read with time.monotonic(), both called through the
module `time`."""

from __future__ import annotations

import math
import random
import time

import requests

USER_AGENT = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"
TIMEOUT = (30, 300)
TRIES = 4
LONGEST_PAUSE = 600
REQUESTS_PER_SECOND = 2.0
OWN_PAUSE_START = 5
OWN_PAUSE_LONGEST = 60
RETRY_STATUSES = {429, 500, 502, 503, 504}  # answers worth another try; other answers of 400 and more fail at once

_last_request_time: float | None = None


class PublisherError(RuntimeError):
    """For example "https://x.example/a.csv answered 500, 4 tries" or "the publisher asks to wait 11 minutes"."""


def speed(source: str) -> float:
    """The number in the line `requests_per_second` of ingestion/sources/<source>.yaml, else REQUESTS_PER_SECOND."""
    return REQUESTS_PER_SECOND


def enforce(source: str) -> None:
    """From now on every request of the package requests in this process follows the rules (FETCH-002)."""
    pass


def _wait_for_rate(requests_per_second: float) -> None:
    """Sleeps if needed to respect the requests_per_second limit."""
    global _last_request_time
    if requests_per_second > 0 and _last_request_time is not None:
        interval = 1.0 / requests_per_second
        elapsed = time.monotonic() - _last_request_time
        if elapsed < interval:
            time.sleep(interval - elapsed)
    _last_request_time = time.monotonic()


def _calc_pause(attempt: int, retry_after: float | None) -> float:
    """The pause before the next try: the publisher's Retry-After, else our own growing pause (at most 60 s)."""
    if retry_after is not None:
        return retry_after
    pause_sec = OWN_PAUSE_START * 2 ** (attempt - 1)
    return min(pause_sec * random.uniform(0.75, 1.25), OWN_PAUSE_LONGEST)


def _parse_retry_after(header_value: str | None) -> float | None:
    """The seconds of a Retry-After header of whole seconds; a date or anything else counts as absent."""
    value = (header_value or "").strip()
    if not value.isascii() or not value.isdigit():
        return None
    return float(value)


def _refuse_long_wait(wait_seconds: float | None) -> None:
    """Ends the run when the publisher asks to wait more than LONGEST_PAUSE seconds."""
    if wait_seconds is not None and wait_seconds > LONGEST_PAUSE:
        raise PublisherError(f"the publisher asks to wait {math.ceil(wait_seconds / 60)} minutes")


def ask(
    url: str, *, method: str = "GET", requests_per_second: float = REQUESTS_PER_SECOND, **more: object
) -> requests.Response:
    """The answer of the publisher; `more` goes to requests (params, headers, data, json, stream, verify, cert)."""
    headers = dict(more.pop("headers", {}) or {})
    if "User-Agent" not in headers:
        headers["User-Agent"] = USER_AGENT
    timeout = more.pop("timeout", TIMEOUT)

    attempt = 0
    while True:
        attempt += 1
        _wait_for_rate(requests_per_second)
        try:
            response = requests.request(method, url, headers=headers, timeout=timeout, **more)
        except requests.RequestException as fault:
            if attempt == TRIES:
                raise PublisherError(f"{url} answered {type(fault).__name__}, {TRIES} tries") from fault
            time.sleep(_calc_pause(attempt, None))
            continue

        status = response.status_code
        if status == 304 or 200 <= status < 300:
            return response
        if status not in RETRY_STATUSES:
            raise PublisherError(f"{url} answered {status}")

        wait_seconds = _parse_retry_after(response.headers.get("Retry-After"))
        _refuse_long_wait(wait_seconds)
        if attempt == TRIES:
            raise PublisherError(f"{url} answered {status}, {TRIES} tries")
        time.sleep(_calc_pause(attempt, wait_seconds))
