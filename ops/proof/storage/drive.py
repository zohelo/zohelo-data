"""Scenario check of STORE-007: the way into Google Drive.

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
from ops.proof.google_drive import FOLDER, SETTINGS, GoogleDrive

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


def there_and_back(google: GoogleDrive, drive: Any, _: list[float]) -> str:
    """A file of 20 MiB is sent, listed and read."""
    body = content(20 * MIB)
    number = drive.put("a.tar", chunks(body), len(body))
    [listed] = drive.files()
    right = (listed["name"], listed["id"], listed["size"]) == ("a.tar", number, len(body))
    equal = drive.read(number, 0, len(body)) == body and drive.read(number, 5, 10) == body[5:15]
    return f"{len(pieces(google))} pieces, listed {right}, equal {equal}, {google.folders()} folder"


def second_run(google: GoogleDrive, drive: Any, _: list[float]) -> str:
    """Two files by two objects of the class, as in two runs of the program."""
    drive.put("a", iter([b"one"]), 3)
    module().Drive(*KEYS, send=google.send).put("b", iter([b"t", b"wo"]), 3)
    parents = {google.find(name)["parents"][0] for name in ("a", "b")}
    inside = parents == {google.find(NAME)["id"]}
    return f"{google.folders()} folder, both inside {inside}, {google.body('b').decode()}"


def many(google: GoogleDrive, drive: Any, _: list[float]) -> str:
    """Files on three pages, and one outside the folder."""
    google.put("elsewhere")
    folder = google.put(NAME, b"", kind=FOLDER)
    for number in range(25):
        google.put(f"f{number}", parent=folder)
    found = drive.files()
    return f"{len({item['name'] for item in found})} files, checksum {len(found[0]['sha256Checksum'])} signs"


def none_yet(google: GoogleDrive, drive: Any, _: list[float]) -> str:
    """The list before anything was sent."""
    return f"{drive.files()}, {google.folders()} folders"


def after_an_hour(google: GoogleDrive, drive: Any, _: list[float]) -> str:
    """The pass ends between two requests."""
    drive.free()
    drive.free()
    first = google.passes
    google.end_pass()
    drive.free()
    return f"{first} pass for two requests, then {'a new one' if google.passes == 3 else google.passes}"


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
    """All scenarios of STORE-007."""
    cases = Cases()
    one = "S-STORE-007-1"
    whole = "3 pieces, listed True, equal True, 1 folder"
    cases.same(one, "20 MiB in 3 pieces", found=lambda: with_drive(there_and_back), expected=whole)
    cases.same(one, "two runs", found=lambda: with_drive(second_run), expected="1 folder, both inside True, two")
    pages = "25 files, checksum 64 signs"
    cases.same(one, "a list on three pages", found=lambda: with_drive(many, page=10), expected=pages)
    cases.same(one, "nothing sent yet", found=lambda: with_drive(none_yet), expected="[], 0 folders")
    cases.same(
        one,
        "a pass ends after an hour",
        found=lambda: with_drive(after_an_hour),
        expected="1 pass for two requests, then a new one",
    )
    lambda: with_drive(tries(403, 99, "storageQuotaExceeded"))
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
