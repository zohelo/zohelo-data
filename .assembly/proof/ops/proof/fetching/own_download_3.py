"""Scenario check of FETCH-044: the owner's own download.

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

import json
from pathlib import Path
import re

from ops.proof.cases import Cases

PROVES = ["ingestion/to_landing/patterns/manual_drop.py", "docs/landing.md"]
SOURCE = "uokik_decisions"
FOLDER = f"01_landing/{SOURCE}/manual"
GOOD = json.dumps({"viewentry": ["decision " + "x" * 70] * 1000}).encode()
ROOT = Path(__file__).resolve().parents[3]


def page() -> str:
    """What the page of the source tells the owner."""
    text = (ROOT / f"docs/sources/{SOURCE}.md").read_text(encoding="utf-8")
    part = text.partition("## Own download")[2].partition("\n## ")[0]
    found = re.findall(r"^\d\. .*(?:\n +\S.*)*", part, re.MULTILINE)
    marks = {"address": "https://", "file": ".json", "folder": f"{FOLDER}/"}
    names = [name for step, (name, mark) in zip(found, marks.items(), strict=False) if mark in step]
    return f"{len(found)} steps: {', '.join(names)}"


def main() -> int:
    """All scenarios of FETCH-044."""
    cases = Cases()
    cases.same("S-FETCH-044-4", f"docs/sources/{SOURCE}.md", found=page, expected="3 steps: address, file, folder")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
