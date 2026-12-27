"""Checks and reduces one file before it is stored.

Moved here from ingestion/to_landing/patterns/bulk_file.py by FETCH-014.
Holds, unchanged: PermanentError, check_format, reducer, reduce_file.
"""

from __future__ import annotations

import gzip
from hashlib import sha256
import importlib
import json
from pathlib import Path
import re
from typing import Any
import zipfile


class PermanentError(RuntimeError):
    """A download failure that retrying will not fix (a 4xx response)."""


def check_format(path: Path, fmt: str) -> dict[str, Any]:
    """Raise when the file is not a valid instance of its declared format; return details."""
    if fmt == "zip":
        with zipfile.ZipFile(path) as archive:
            bad = archive.testzip()
            if bad:
                raise RuntimeError(f"ZIP member failed its CRC: {bad}")
            return {"members": [(i.filename, i.file_size) for i in archive.infolist()]}
    if fmt == "7z":  # the 7-Zip tool of the runner image tests every member's CRC
        import shutil
        import subprocess

        tool = shutil.which("7z") or shutil.which("7za")
        if not tool:
            raise RuntimeError("7z is not installed")
        try:
            tested = subprocess.run(
                [tool, "t", "-bd", str(path)], capture_output=True, text=True, errors="replace", timeout=1800
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("7z test took longer than 30 minutes") from exc
        if tested.returncode != 0:
            raise RuntimeError(f"7z archive failed its test: {(tested.stdout + tested.stderr)[-300:]}")
        return {}
    if fmt == "json":  # an API answer cut off mid-stream (HTTP 200, no Content-Length) is not landed
        with path.open("rb") as handle:
            head = handle.read(1024)
        if head.lstrip().lower().startswith((b"<html", b"<!doctype")):
            # An HTML page answered with 200 (a firewall's "Request Rejected", an error page) is not landed, nor
            # retried: retrying a block only repeats the refused request (eli_pl, #3626).
            title = re.search(rb"<title>([^<]{0,80})</title>", head, re.IGNORECASE)
            support = re.search(rb"support ID is:\s*<?(\d{6,})", head, re.IGNORECASE)
            raise PermanentError(
                "an HTML page instead of JSON"
                + (f": {title.group(1).decode(errors='replace').strip()}" if title else "")
                + (f" (support ID {support.group(1).decode()})" if support else "")
            )
        try:
            with path.open("rb") as handle:
                json.load(handle)
        except ValueError as exc:
            raise RuntimeError(f"not a complete JSON document: {str(exc)[:120]}") from exc
        return {}
    if fmt == "pdf":  # an HTML page (an error or a bot challenge) answered with 200 is not landed, nor retried
        with path.open("rb") as handle:
            if handle.read(5) != b"%PDF-":
                raise PermanentError("not a PDF (an HTML or challenge page?)")
        return {}
    if fmt == "gzip":
        with gzip.open(path) as handle:
            while handle.read(8 << 20):
                pass
    return {}


def reducer(kind: str) -> Any:
    """The function that keeps only the allowed part of a downloaded file (``reduce:`` in a file declaration):
    ``news_feed``, or the name of a source's own Landing module ``ingestion/to_landing/<kind>/`` that exposes
    ``reduce_landing(body: bytes) -> bytes`` (so a source adds no line here, D34)."""
    if kind == "news_feed":
        from ingestion.to_bronze.news_feeds.load import reduce_feed

        return reduce_feed
    if re.fullmatch(r"[a-z0-9_]+", kind or ""):
        name = f"ingestion.to_landing.{kind}"
        try:
            module = importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name != name:  # the module exists and lacks a dependency: say so, not "unknown"
                raise
            module = None
        if callable(getattr(module, "reduce_landing", None)):
            return module.reduce_landing
    raise ValueError(f"unknown reduce: {kind!r}")


def reduce_file(path: Path, kind: str) -> tuple[str, int]:
    """Rewrite the downloaded file in place with only its allowed part; returns the new (sha256, size)."""
    body = reducer(kind)(path.read_bytes())
    path.write_bytes(body)
    return sha256(body).hexdigest(), len(body)
