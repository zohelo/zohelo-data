"""The marks of the last copy of a file, and the question whether the publisher still has that copy (FETCH-003).

A request for a file that has a receipt carries If-None-Match with the ETag of that copy, else If-Modified-Since with
its Last-Modified. Only the address the copy came from gets these marks. Answer 304 means nothing new to store."""

from __future__ import annotations

from typing import Any

from ingestion.to_landing.patterns import http


def marks(held: list[dict[str, Any]], url: str) -> dict[str, str]:
    """The headers that ask for a change: the marks of the newest copy, when it came from this address."""
    if not held or held[-1].get("source_url") != url:
        return {}
    kept = (held[-1].get("detail") or {}).get("http") or {}
    if kept.get("etag"):
        return {"If-None-Match": kept["etag"]}
    if kept.get("last_modified"):
        return {"If-Modified-Since": kept["last_modified"]}
    return {}


def unchanged(url: str, held: list[dict[str, Any]]) -> bool:
    """True when the publisher answers 304 to a request carrying the marks of the newest copy."""
    headers = marks(held, url)
    if not headers:
        return False
    response = http.ask(url, headers=headers, stream=True)
    response.close()  # headers only; the body is not read
    return response.status_code == 304
