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
WEB = b"<html><head><title>Sign in</title></head><body>Please sign in</body></html>"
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


def other_name(*, with_good: bool = False) -> tuple[str, str, str]:
    """A file with another name, alone or beside a good one."""
    with Files() as files:
        owner = Owner(files)
        key = owner.put("list.json", GOOD)
        if with_good:
            owner.put(NAME, GOOD)
        code = owner.run()
        left = "left where it is" if key in files.keys(FOLDER) else "gone"
        return owner.warned("not used"), owner.state(), f"{code}, {len(owner.stored())} stored, {left}"


def web_page() -> tuple[str, str, str]:
    """A web page under the expected name, and a good file of another day."""
    with Files() as files:
        owner = Owner(files)
        key = owner.put(NAME, WEB, "2026-12-26")
        owner.put(NAME, GOOD, "2026-12-27")
        code = owner.run()
        left = "left where it is" if key in files.keys(FOLDER) else "gone"
        only = "only the good one stored" if owner.stored() == [GOOD] else f"{len(owner.stored())} stored"
        return owner.warned("refused"), owner.state(), f"{code}, {only}, {left}"


def repaired() -> str:
    """The owner takes the wrong file away and brings the right one."""
    with Files() as files:
        owner = Owner(files)
        key = owner.put("list.json", GOOD)
        owner.run()
        before = owner.state().split(": ")[1]
        files.files.delete_object(Bucket=BUCKETS[0], Key=key)
        owner.put(NAME, GOOD)
        owner.run()
        return f"{before}, then {owner.state()}"


def page() -> str:
    """What the page of the source tells the owner."""
    text = (ROOT / f"docs/sources/{SOURCE}.md").read_text(encoding="utf-8")
    part = text.partition("## Own download")[2].partition("\n## ")[0]
    found = re.findall(r"^\d\. .*(?:\n +\S.*)*", part, re.MULTILINE)
    marks = {"address": "https://", "file": ".json", "folder": f"{FOLDER}/"}
    names = [name for step, (name, mark) in zip(found, marks.items(), strict=False) if mark in step]
    return f"{len(found)} steps: {', '.join(names)}"


def main() -> int:
    """All scenarios of FETCH-009."""
    cases = Cases()
    cases.same("S-FETCH-009-1", "uokik_2026.json, 81 KB", found=good, expected="1 file stored with receipt")
    cases.same("S-FETCH-009-1", "two days", found=two_days, expected="2 files stored with receipt")
    cases.same("S-FETCH-009-1", "the Archive", found=goes, expected="kept: [True, True, False], stored 1 time")
    name = 'not used: "list.json", expected a name like "uokik*.json"'
    waiting = f"{SOURCE}: waiting: {name}"
    cases.same("S-FETCH-009-2", "list.json", found=lambda: other_name()[0], expected=name)
    cases.same("S-FETCH-009-2", "the alert", found=lambda: other_name()[1], expected=waiting)
    cases.same(
        "S-FETCH-009-2",
        "list.json beside a good file",
        found=lambda: other_name(with_good=True)[1:],
        expected=(waiting, "0, 1 stored, left where it is"),
    )
    cases.same("S-FETCH-009-2", "the right file came", found=repaired, expected=f"waiting, then {SOURCE}: good: ")
    web = "refused: a web page, not JSON"
    cases.same("S-FETCH-009-3", "uokik_2026.json that starts with <html", found=lambda: web_page()[0], expected=web)
    cases.same(
        "S-FETCH-009-3",
        "the alert and the good file of the next day",
        found=lambda: web_page()[1:],
        expected=(f"{SOURCE}: waiting: {web}", "0, only the good one stored, left where it is"),
    )
    cases.same("S-FETCH-009-4", f"docs/sources/{SOURCE}.md", found=page, expected="3 steps: address, file, folder")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
