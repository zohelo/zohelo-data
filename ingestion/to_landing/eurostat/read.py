"""Asks Eurostat for one address and reads the answer."""

from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import threading
import time
from urllib.parse import urljoin, urlsplit
import zlib

import urllib3

from ingestion.to_landing.eurostat.inventory import (
    FullSourceAdapterError,
    parse_eurostat_async,
)

OFFICIAL_HOST = "ec.europa.eu"

USER_AGENT = "zohelo-data-eurostat-bulk-landing/1 (manual, polite; github.com/zohelo/zohelo-data)"


CHUNK = 1024 * 1024

MAX_SMALL_BODY = 64 * 1024

CONNECT_TIMEOUT = 30

READ_TIMEOUT = 300

DEFAULT_BACKOFF = 60  # seconds, when 429/503 carries no Retry-After

MAX_RETRY_AFTER = 3600

MIN_FREE_DISK = 2 * 1024**3


def transport_url(url: str) -> str:
    """Map a validated official URL to the address actually requested (identity)."""
    return url


# --------------------------------------------------------------------------- helpers


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def require_official(url: str) -> str:
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or (parts.hostname or "").lower() != OFFICIAL_HOST
        or parts.port not in (None, 443)
        or parts.username
        or parts.password
    ):
        raise FullSourceAdapterError(f"refusing non-official URL: {url[:200]}")
    return url


def retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())


# --------------------------------------------------------------------------- politeness


class Pacer:
    """One pause shared by all workers: a 429/503 stops every new request."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pause_until = 0.0
        self._consecutive = 0
        self.events: list[dict] = []

    def throttle(self, status: int, retry_after: float | None) -> float:
        with self._lock:
            self._consecutive += 1
            if retry_after is None:
                delay = min(900.0, DEFAULT_BACKOFF * 2 ** min(self._consecutive - 1, 4))
            else:
                delay = min(float(MAX_RETRY_AFTER), max(1.0, retry_after))
            until = time.monotonic() + delay
            if until > self._pause_until:
                self._pause_until = until
            self.events.append(
                {"at": utc_now(), "status": status, "retry_after": retry_after, "pause_seconds": round(delay, 1)}
            )
            log(
                {
                    "event": "provider_pause",
                    "status": status,
                    "retry_after": retry_after,
                    "pause_seconds": round(delay, 1),
                }
            )
            return delay

    def ok(self) -> None:
        with self._lock:
            self._consecutive = 0

    def wait(self, deadline: float) -> bool:
        """Sleep through a shared pause; False when it would cross ``deadline``."""
        while True:
            with self._lock:
                remaining = self._pause_until - time.monotonic()
            if remaining <= 0:
                return True
            if time.monotonic() + remaining > deadline:
                return False
            time.sleep(min(remaining, 5.0))


_print_lock = threading.Lock()


def log(value: dict) -> None:
    with _print_lock:
        print(json.dumps(value, sort_keys=True, default=str), flush=True)


# --------------------------------------------------------------------------- download


class Throttled(Exception):
    def __init__(self, status: int, retry_after: float | None) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status
        self.retry_after = retry_after


class Retryable(Exception):
    pass


class Failed(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail[:400]


class GzipCheck:
    """Streaming, constant-memory integrity check of a (multi-member) gzip stream."""

    def __init__(self) -> None:
        self._d = None
        self._padding = False
        self.members = 0
        self.decompressed_bytes = 0
        self.prefix = bytearray()

    def _take(self, out: bytes) -> None:
        self.decompressed_bytes += len(out)
        if len(self.prefix) < 4096:
            self.prefix += out[: 4096 - len(self.prefix)]

    def feed(self, data: bytes) -> None:
        while data:
            if self._d is None:
                if self.members:
                    stripped = data.lstrip(b"\x00")
                    if len(stripped) != len(data):
                        self._padding = True
                    data = stripped
                    if not data:
                        return
                    if self._padding:
                        raise zlib.error("data after gzip padding")
                self._d = zlib.decompressobj(wbits=31)
                self.members += 1
            self._take(self._d.decompress(data, CHUNK))
            while self._d.unconsumed_tail:
                self._take(self._d.decompress(self._d.unconsumed_tail, CHUNK))
            if self._d.eof:
                data = self._d.unused_data
                self._d = None
            else:
                data = b""

    def finish(self) -> None:
        if self._d is not None:
            self._take(self._d.flush())
            raise zlib.error("gzip stream ends inside a member (truncated)")
        if not self.members:
            raise zlib.error("empty gzip stream")


class Download:
    def __init__(
        self,
        status: int,
        final_url: str,
        headers: dict,
        path: Path,
        sha256: str,
        size: int,
        gzip: GzipCheck | None,
        small: bytes,
    ) -> None:
        self.status = status
        self.final_url = final_url
        self.headers = headers
        self.path = path
        self.sha256 = sha256
        self.size = size
        self.gzip = gzip
        self.small = small


KEPT_HEADERS = (
    "content-type",
    "content-length",
    "content-encoding",
    "content-disposition",
    "last-modified",
    "etag",
    "date",
)


def fetch(
    session, url: str, dest: Path, hard_deadline: float, max_bytes: int | None = None, allow_plain: bool = False
) -> Download:
    """One GET, body streamed to ``dest`` with SHA-256 and gzip verification."""
    current = require_official(url)
    for _ in range(6):
        if time.monotonic() > hard_deadline:
            raise Failed("aborted_time_budget", "hard deadline reached before request")
        try:
            response = session.get(
                transport_url(current),
                stream=True,
                allow_redirects=False,
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
                headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
            )
        except Exception as exc:  # connection errors, timeouts
            raise Retryable(f"{type(exc).__name__}: {exc}") from exc
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get("Location", "")
            response.close()
            current = require_official(urljoin(current, location))
            continue
        break
    else:
        raise Failed("too_many_redirects", current)

    with response:
        status = response.status_code
        headers = {k: response.headers[k] for k in KEPT_HEADERS if k in response.headers}
        if status in (429, 503):
            raise Throttled(status, retry_after_seconds(response.headers.get("Retry-After")))
        if status != 200:
            try:
                small = response.raw.read(MAX_SMALL_BODY, decode_content=False) or b""
            except (OSError, urllib3.exceptions.HTTPError):  # body unreadable; the status decides
                small = b""
            return Download(status, current, headers, dest, "", len(small), None, small)

        expected = response.headers.get("Content-Length")
        expected = int(expected) if expected and expected.isdigit() else None
        digest = hashlib.sha256()
        size = 0
        check: GzipCheck | None = None
        head = b""
        decided = False
        try:
            with dest.open("wb") as handle:
                for chunk in response.raw.stream(CHUNK, decode_content=False):
                    if not chunk:
                        continue
                    if time.monotonic() > hard_deadline:
                        raise Failed("aborted_time_budget", "hard deadline reached mid-download")
                    handle.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
                    if not decided:
                        head += chunk
                        if len(head) < 2:
                            continue
                        decided = True
                        if head[:2] == b"\x1f\x8b":
                            check = GzipCheck()
                            check.feed(head)
                        head = head[:MAX_SMALL_BODY]
                    elif check is not None:
                        check.feed(chunk)
                    if check is None and not allow_plain and size > MAX_SMALL_BODY:
                        raise Failed("not_gzip", "non-gzip body larger than a control envelope")
                    if max_bytes is not None and size > max_bytes:
                        raise Failed("too_large", f"body exceeds {max_bytes} bytes")
                    if size % (64 * CHUNK) < len(chunk) and shutil.disk_usage(dest.parent).free < MIN_FREE_DISK // 2:
                        raise Failed("runner_disk_low", "free disk fell below 1 GiB")
        except (Failed, zlib.error):
            raise
        except Exception as exc:  # ChunkedEncodingError, ProtocolError, read timeout
            raise Retryable(f"{type(exc).__name__}: {exc}") from exc
        if expected is not None and "content-encoding" not in headers and size != expected:
            raise Retryable(f"truncated body: {size} of {expected} bytes")
        if check is not None:
            check.finish()
        small = b"" if check is not None else head
        return Download(status, current, headers, dest, digest.hexdigest(), size, check, small)


def classify_body(result: Download) -> tuple[str, dict]:
    """Return ('data'|'envelope'|'needs_partition', info) or raise Failed."""
    if result.status == 413:
        return "needs_partition", {"http_status": 413}
    if result.status == 404:
        raise Failed("not_found", result.small[:300].decode("utf-8", "replace"))
    if result.status != 200:
        fault = provider_fault(result.small)
        if fault and fault.get("fault_type") == "NOT_AVAILABLE":
            # Listed in the inventory but withdrawn/unavailable at Eurostat (seen as HTTP 401).
            raise Failed("not_available", fault.get("fault_message", ""))
        raise Failed(f"http_{result.status}", result.small[:300].decode("utf-8", "replace"))
    if result.gzip is not None:
        body = bytes(result.gzip.prefix)
        if body.lstrip()[:1] == b"<":
            if result.size > MAX_SMALL_BODY:
                raise Failed("unexpected_content", "large gzip body starting with XML")
            import gzip as _gzip

            body = _gzip.decompress(result.path.read_bytes())
            return "envelope", parse_envelope(body)
        if re.search(rb'"status"\s*:\s*413', body):
            return "needs_partition", {"provider_body": body[:200].decode("utf-8", "replace")}
        first_line = body.split(b"\n", 1)[0].lower()
        if b"\\time_period" not in first_line:
            raise Failed("unexpected_content", "gzip body is not a Eurostat TSV (no \\TIME_PERIOD header)")
        return "data", {}
    body = result.small
    if body.lstrip()[:1] == b"<":
        return "envelope", parse_envelope(body)
    if re.search(rb'"status"\s*:\s*413', body):
        return "needs_partition", {"provider_body": body[:200].decode("utf-8", "replace")}
    raise Failed("not_gzip", body[:200].decode("utf-8", "replace"))


def provider_fault(body: bytes) -> dict | None:
    """Parse a small Eurostat SOAP fault body, if that is what it is."""
    if not body or body.lstrip()[:1] != b"<":
        return None
    try:
        return parse_eurostat_async(body)
    except FullSourceAdapterError:
        return None


def parse_envelope(body: bytes) -> dict:
    try:
        return parse_eurostat_async(body)
    except FullSourceAdapterError as exc:
        raise Failed("bad_async_envelope", str(exc)) from exc
