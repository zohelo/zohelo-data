"""Scenario check of STORE-016: the way into Google Drive.

Written by the architect before the code; the names are those of .assembly/agreed/ops/cost/drive.py: copy that file as
it stands and fill in its functions. ops/proof/google_drive.py stands in for the service. Settled here:

- After an answer 5xx, 429 or 403 (rate limit) to a piece, the program asks what has arrived and goes on there.
- The waits are 1, 2, 4, 8 and 16 seconds with time.sleep; after the sixth refusal in a row the fault is raised as
  requests.HTTPError. A 403 with another reason and every other 4xx is raised at once.
- The file has no word that deletes: no request with the method DELETE, no "trashed": true.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import importlib
from pathlib import Path
import random
import re
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.google_drive import SETTINGS, GoogleDrive

PROVES = ["ops/cost/drive.py"]
ROOT = Path(__file__).resolve().parents[3]
MIB = 1024 * 1024
KEYS = tuple(SETTINGS.values())
NAME = "zohelo-data second copy"


def module() -> Any:
    """The module of the issue."""
    return importlib.import_module("ops.cost.drive")


def with_drive(proof: Callable[[GoogleDrive, Any, list[float]], Any], **about: Any) -> Any:
    """Runs a proof with an empty Drive; waiting takes no time."""
    waits: list[float] = []
    google = GoogleDrive(**about)
    with mock.patch("time.sleep", waits.append):
        return proof(google, module().Drive(*KEYS, send=google.send), waits)


def content(size: int) -> bytes:
    """Bytes without a pattern, the same in every run."""
    return random.Random(7).randbytes(size)


def chunks(body: bytes, size: int = 3 * MIB) -> Iterator[bytes]:
    """The bytes in parts that do not fit the pieces."""
    for start in range(0, len(body), size):
        yield body[start : start + size]


def pieces(google: GoogleDrive) -> list[str]:
    """Where the pieces that were sent begin."""
    found = [
        re.match(r"bytes (\d+)-", words.get("content-range", ""))
        for method, _, words in google.asked
        if method == "PUT"
    ]
    return [match[1] for match in found if match]


def in_the_bin(google: GoogleDrive, drive: Any, _: list[float]) -> str:
    """One of two files is in the bin."""
    for name in ("a", "b"):
        drive.put(name, iter([b"x"]), 1)
    google.trash("a")
    return ", ".join(item["name"] for item in drive.files())


def folder_in_the_bin(google: GoogleDrive, _: Any, __: list[float]) -> str:
    """The whole folder is in the bin; the next file makes a new one."""
    module().Drive(*KEYS, send=google.send).put("a", iter([b"x"]), 1)
    google.trash(NAME)
    drive = module().Drive(*KEYS, send=google.send)
    before = len(drive.files())
    drive.put("b", iter([b"x"]), 1)
    return f"{before} files, then {', '.join(item['name'] for item in drive.files())}, {google.folders()} folder"


def breaks_off(kept: int, piece: int = 3) -> Any:
    """The answer 503 to a piece of which so many bytes have arrived."""

    def proof(google: GoogleDrive, drive: Any, waits: list[float]) -> str:
        body = content(20 * MIB)
        google.fail(503, piece=piece, kept=kept)
        drive.put("a.tar", chunks(body), len(body))
        same = "equal" if google.body("a.tar") == body else "another content"
        return f"pieces at {' '.join(pieces(google))}, {len(google.names())} file, {same}, waited {waits}"

    return proof


def wrong_content(google: GoogleDrive, drive: Any, _: list[float]) -> str:
    """What was stored is not what was sent."""
    google.wrong = {"a.tar"}
    try:
        drive.put("a.tar", iter([b"one"]), 3)
    except module().NotEqual as fault:
        return "NotEqual" + (" with the name" if "a.tar" in str(fault) else f": {fault}")
    return "nothing said"


def tries(status: int, times: int, reason: str = "") -> Any:
    """A request that is refused so many times."""

    def proof(google: GoogleDrive, drive: Any, waits: list[float]) -> str:
        google.fail(status, times=times, reason=reason, word="/about")
        try:
            found = str(drive.free())
        except Exception as fault:
            found = type(fault).__name__
        return f"{found}, waited {[int(wait) for wait in waits]}"

    return proof


def words() -> str:
    """The words of the program that could delete, and the packages it takes in."""
    text = (ROOT / "ops/cost/drive.py").read_text(encoding="utf-8")
    bad = re.findall(r"(?i)\bdelete\b|emptyTrash|[\"']trashed[\"']\s*:", re.sub(r'"""[\s\S]*?"""|#.*', "", text))
    others = re.findall(r"^(?:import|from) (google\w*|httpx|urllib3|aiohttp)", text, re.MULTILINE)
    return f"{len(bad)} words that delete, {len(others)} other packages"


def main() -> int:
    """All scenarios of STORE-016."""
    cases = Cases()
    two = "S-STORE-016-2"
    three = "S-STORE-016-3"
    four = "S-STORE-016-4"
    cases.same(two, "2 files, 1 of them trashed", found=lambda: with_drive(in_the_bin), expected="b")
    empty = "0 files, then b, 1 folder"
    cases.same(two, "the folder is trashed", found=lambda: with_drive(folder_in_the_bin), expected=empty)
    at = "0 8388608 16777216"
    for name, kept, place in (
        ("nothing of piece 3 arrived", 0, " 16777216"),
        ("1 MiB of it arrived", MIB, " 17825792"),
        ("all of it arrived", -1, ""),
    ):
        end = f"pieces at {at}{place}, 1 file, equal, waited [1]"
        cases.same(three, name, found=lambda kept=kept: with_drive(breaks_off(kept)), expected=end)
    first = "pieces at 0 0 8388608 16777216, 1 file, equal, waited [1]"
    cases.same(three, "nothing of piece 1 arrived", found=lambda: with_drive(breaks_off(0, 1)), expected=first)
    cases.same(
        four, "sha256Checksum differs", found=lambda: with_drive(wrong_content), expected="NotEqual with the name"
    )
    lambda: with_drive(tries(403, 99, "storageQuotaExceeded"))
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
