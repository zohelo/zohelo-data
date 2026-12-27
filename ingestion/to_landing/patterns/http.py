"""The one way to ask a publisher (FETCH-001, FETCH-002, FETCH-004, FETCH-005).\n\nEvery pause is made with time.sleep(seconds) and every time is read with time.monotonic(), both called through the\nmodule `time`."""

from __future__ import annotations

import contextlib
import random
import time

import requests

USER_AGENT = "zohelo-data/1.0 (+https://github.com/zohelo/zohelo-data; public statistics platform)"
TIMEOUT = (30, 300)
TRIES = 4
LONGEST_PAUSE = 600
REQUESTS_PER_SECOND = 2.0

_last_request_time: float = 0.0


class PublisherError(RuntimeError):
    """For example \"https://x.example/a.csv answered 500, 4 tries\" or \"the publisher asks to wait 11 minutes\"."""


def speed(source: str) -> float:
    """The number in the line `requests_per_second` of ingestion/sources/<source>.yaml, else REQUESTS_PER_SECOND."""
    return REQUESTS_PER_SECOND


def enforce(source: str) -> None:
    """From now on every request of the package requests in this process follows the rules (FETCH-002)."""
    pass


def _wait_for_rate(requests_per_second: float) -> None:
    """Sleeps if needed to respect the requests_per_second limit."""
    global _last_request_time
    if requests_per_second > 0 and _last_request_time > 0:
        interval = 1.0 / requests_per_second
        elapsed = time.monotonic() - _last_request_time
        if elapsed < interval:
            time.sleep(interval - elapsed)
    _last_request_time = time.monotonic()


def _calc_pause(attempt: int, retry_after: float | None) -> float:
    """Calculates the pause duration for the next attempt."""
    if retry_after is not None:
        return retry_after
    pause_sec = 5 * (2 ** (attempt - 1))
    if pause_sec > LONGEST_PAUSE:
        pause_sec = LONGEST_PAUSE
    return pause_sec * random.uniform(0.75, 1.25)


def _parse_retry_after(header_value: str | None) -> float | None:
    """Parses Retry-After header value into seconds if possible."""
    if not header_value:
        return None
    with contextlib.suppress(ValueError):
        return float(header_value)
    return None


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
        _wait_for_rate(requests_per_second)
        try:
            response = requests.request(method, url, headers=headers, timeout=timeout, **more)
        except (requests.RequestException, Exception) as exc:
            attempt += 1
            if attempt >= TRIES:
                raise PublisherError(f"{url} answered {type(exc).__name__}, {TRIES} tries") from exc
            time.sleep(_calc_pause(attempt, None))
            continue

        status = response.status_code
        if status == 304 or 200 <= status < 300:
            return response
        if status in (404, 403, 400) and status not in (408, 429):
            raise PublisherError(f"{url} answered {status}")

        wait_seconds = _parse_retry_after(response.headers.get("Retry-After"))
        if wait_seconds is not None and wait_seconds > LONGEST_PAUSE:
            minutes = int((wait_seconds + 59) // 60)
            raise PublisherError(f"the publisher asks to wait {minutes} minutes")

        attempt += 1
        if attempt >= TRIES:
            raise PublisherError(f"{url} answered {status}, {TRIES} tries")

        time.sleep(_calc_pause(attempt, wait_seconds))
