"""Scenario check of FETCH-009: the owner's own download.

Written by the architect before the code. It puts files into the folder of the owner in a store made for the check and
runs the step that fetches uokik_decisions. What it relies on:

    the step      ingestion/to_landing/patterns/bulk_file.py, main("uokik_decisions", "load"); it ends with 0 when a
                  file is not used, so that the good files of the same run go on
    printed       "<n> file stored with receipt" ("files" when there are more), on a line of its own; for each file that
                  is not used one warning (a line that begins with [warning] or ::warning) with the words of the reason:
                      not used: "list.json", expected a name like "uokik*.json"
                      refused: a web page, not JSON
    the alert     health.json makes it from the file _control/state/own_download_<source>.json in the bucket of the
                  lakehouse: {"source": ..., "state": "waiting", "reason": <the words of the warning>}, several reasons
                  joined by "; ". When every file could be used the state is "good" and the reason ""
    the page      docs/sources/uokik_decisions.md, written with SRC-004
"""

from __future__ import annotations

import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import re

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.store import BUCKETS

PROVES = ["ingestion/to_landing/patterns/manual_drop.py", "docs/landing.md"]
SOURCE = "uokik_decisions"
FOLDER = f"01_landing/{SOURCE}/manual"
NAME = "uokik_2026.json"
GOOD = json.dumps({"viewentry": ["decision " + "x" * 70] * 1000}).encode()
ROOT = Path(__file__).resolve().parents[3]


class Owner:
    """The folder of the owner and what the step says about it."""

    def __init__(self, files: Files) -> None:
        self.files = files
        self.printed = ""

    def put(self, name: str, body: bytes, day: str = "2026-12-27") -> str:
        """The owner puts one file into the folder of a day."""
        key = f"{FOLDER}/{day}/{name}"
        self.files.put(key, body)
        return key

    def run(self) -> int:
        """The step that fetches the source."""
        from ingestion.to_landing.patterns import bulk_file

        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = bulk_file.main(SOURCE, "load")
        self.printed = printed.getvalue()
        return int(code)

    def stored(self) -> list[bytes]:
        """The bytes of every file that was stored with a receipt which describes it."""
        bodies = [(self.files.read(r["object"]["key"]), r["sha256"]) for r in self.files.receipts(SOURCE)]
        return [body for body, digest in bodies if sha256(body).hexdigest() == digest]

    def warned(self, start: str) -> str:
        """The words of the one warning that begin like this."""
        lines = [line for line in self.printed.splitlines() if re.match(r"(\[warning\]|::warning)", line)]
        texts = [line.replace("\\", "") for line in lines if start in line]
        end = '.json"' if start.startswith("not used") else "JSON"
        found = [m[0] for text in texts if (m := re.search(rf"{start}.*{re.escape(end)}", text))]
        return found[0] if len(found) == 1 else f"{len(found)} warnings: {self.printed[-400:]}"

    def state(self) -> str:
        """What the alert is made from."""
        state = json.loads(self.files.read(f"_control/state/own_download_{SOURCE}.json", BUCKETS[1]))
        return f"{state['source']}: {state['state']}: {state['reason']}"


def good() -> str:
    """A file with the expected name."""
    with Files() as files:
        owner = Owner(files)
        owner.put(NAME, GOOD)
        code = owner.run()
        lines = [line.strip() for line in owner.printed.splitlines() if "with receipt" in line and "{" not in line]
        if code or owner.stored() != [GOOD]:
            return f"ended with {code}, {len(owner.stored())} stored"
        return "; ".join(lines) or "nothing said"


def goes() -> str:
    """The file of the owner before and after the Archive holds the same bytes."""
    from ingestion.common.r2 import archive_key

    with Files() as files:
        owner, there = Owner(files), []
        key = owner.put(NAME, GOOD)
        for _ in range(2):
            owner.run()
            there.append(key in files.keys(FOLDER))
        files.put(archive_key(SOURCE, sha256(GOOD).hexdigest(), key), GOOD)
        owner.run()
        there.append(key in files.keys(FOLDER))
        return f"kept: {there}, stored {len(owner.stored())} time"


def two_days() -> str:
    """Two downloads wait, from two days."""
    with Files() as files:
        owner = Owner(files)
        owner.put(NAME, GOOD, "2026-12-26")
        owner.put(NAME, GOOD.replace(b"decision", b"judgment"), "2026-12-27")
        owner.run()
        return next((line for line in owner.printed.splitlines() if line.endswith("with receipt")), "nothing said")


def main() -> int:
    """All scenarios of FETCH-009."""
    cases = Cases()
    cases.same("S-FETCH-009-1", "uokik_2026.json, 81 KB", found=good, expected="1 file stored with receipt")
    cases.same("S-FETCH-009-1", "two days", found=two_days, expected="2 files stored with receipt")
    cases.same("S-FETCH-009-1", "the Archive", found=goes, expected="kept: [True, True, False], stored 1 time")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
