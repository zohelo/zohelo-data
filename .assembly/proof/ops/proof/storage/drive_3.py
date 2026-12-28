"""Scenario check of STORE-017: the way into Google Drive.

Written by the architect before the code; the names are those of .assembly/agreed/ops/cost/drive.py: copy that file as
it stands and fill in its functions. ops/proof/google_drive.py stands in for the service. Settled here:

- After an answer 5xx, 429 or 403 (rate limit) to a piece, the program asks what has arrived and goes on there.
- The waits are 1, 2, 4, 8 and 16 seconds with time.sleep; after the sixth refusal in a row the fault is raised as
  requests.HTTPError. A 403 with another reason and every other 4xx is raised at once.
- The file has no word that deletes: no request with the method DELETE, no "trashed": true.
"""

from __future__ import annotations

from collections.abc import Callable
import importlib
from pathlib import Path
import re
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.google_drive import SETTINGS, GoogleDrive

PROVES = ["ops/cost/drive.py"]
ROOT = Path(__file__).resolve().parents[3]
KEYS = tuple(SETTINGS.values())


def module() -> Any:
    """The module of the issue."""
    return importlib.import_module("ops.cost.drive")


def with_drive(proof: Callable[[GoogleDrive, Any, list[float]], Any], **about: Any) -> Any:
    """Runs a proof with an empty Drive; waiting takes no time."""
    waits: list[float] = []
    google = GoogleDrive(**about)
    with mock.patch("time.sleep", waits.append):
        return proof(google, module().Drive(*KEYS, send=google.send), waits)


def says_no(word: str, ask: str) -> Any:
    """The fault when Google gives no pass, for each function."""

    def proof(google: GoogleDrive, drive: Any, waits: list[float]) -> str:
        google.refused = word
        use = {
            "files": drive.files,
            "put": lambda: drive.put("a", iter([b"x"]), 1),
            "read": lambda: drive.read("id-1", 0, 1),
            "free": drive.free,
        }
        return _fault(use[ask], waits)

    return proof


def _fault(use: Callable[[], Any], waits: list[float]) -> str:
    try:
        use()
    except Exception as fault:
        told = f"{fault!r} {fault.__cause__!r}"
        kept = [key for key in (*KEYS, "made-up-pass") if key in told]
        return f"{type(fault).__name__}, {'a key in the text' if kept else 'no key in the text'}, {len(waits)} waits"
    return "nothing said"


def no_settings(google: GoogleDrive, _: Any, waits: list[float]) -> str:
    """The settings are empty, as before the owner made the keys."""
    told = _fault(module().Drive("", "", "", send=google.send).files, waits)
    return f"{told}, {len(google.asked)} requests"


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


def rest(google: GoogleDrive, drive: Any, _: list[float]) -> Any:
    """What free gives."""
    return drive.free()


def words() -> str:
    """The words of the program that could delete, and the packages it takes in."""
    text = (ROOT / "ops/cost/drive.py").read_text(encoding="utf-8")
    bad = re.findall(r"(?i)\bdelete\b|emptyTrash|[\"']trashed[\"']\s*:", re.sub(r'"""[\s\S]*?"""|#.*', "", text))
    others = re.findall(r"^(?:import|from) (google\w*|httpx|urllib3|aiohttp)", text, re.MULTILINE)
    return f"{len(bad)} words that delete, {len(others)} other packages"


def main() -> int:
    """All scenarios of STORE-017."""
    cases = Cases()
    five = "S-STORE-017-5"
    six = "S-STORE-017-6"
    refused = "KeyRefused, no key in the text, 0 waits"
    for ask in ("files", "put", "read", "free"):
        cases.same(
            five,
            f"invalid_grant, {ask}",
            found=lambda ask=ask: with_drive(says_no("invalid_grant", ask)),
            expected=refused,
        )
    cases.same(five, "invalid_client", found=lambda: with_drive(says_no("invalid_client", "free")), expected=refused)
    cases.same(five, "empty settings", found=lambda: with_drive(no_settings), expected=f"{refused}, 0 requests")
    left = 3_800_000_000_000
    cases.same(six, "a plan with a limit", found=lambda: with_drive(rest, usage=1_200_000_000_000), expected=left)
    cases.same(six, "a plan without a limit", found=lambda: with_drive(rest, limit=None), expected=None)
    good = f"{left}, waited [1, 2, 4, 8, 16]"
    for status, reason in ((503, ""), (429, ""), (403, "rateLimitExceeded"), (403, "userRateLimitExceeded")):
        cases.same(
            six,
            f"{status} {reason} five times".replace("  ", " "),
            found=lambda status=status, reason=reason: with_drive(tries(status, 5, reason), usage=1_200_000_000_000),
            expected=good,
        )
    given_up = "HTTPError, waited [1, 2, 4, 8, 16]"
    cases.same(six, "503 for ever", found=lambda: with_drive(tries(503, 99)), expected=given_up)
    at_once = lambda: with_drive(tries(403, 99, "storageQuotaExceeded"))  # noqa: E731
    cases.same(six, "another refusal", found=at_once, expected="HTTPError, waited []")
    cases.same(five, "the program itself", found=words, expected="0 words that delete, 0 other packages")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
