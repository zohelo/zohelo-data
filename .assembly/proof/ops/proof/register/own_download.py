"""Scenario check of SRC-004: the page of a source with own download says what to do.

Written by the architect before the code. The page of uokik_decisions is a text of this change; the rule is tried on
small folders. What it relies on:

    ingestion/common/own_download.py   check_pull_request(root) gives one text for each page that is refused (OPER-037);
                                       the text begins with the name of the page, "uokik_decisions.md: ..."
    a source with own download         has a file with "manual: <name pattern>" in ingestion/sources/<source>.yaml
    the page                           docs/sources/<source>.md with a part "## Own download", in which three numbered
                                       steps stand: the first has the address of the page to open (https://...), the
                                       second a file name that fits the pattern, the third the folder
                                       01_landing/<source>/manual/<YYYY-MM-DD>/
"""

from __future__ import annotations

import importlib
from pathlib import Path
import re
import tempfile

from ops.proof.cases import Cases

PROVES = ["ingestion/common/own_download.py", "docs/sources/uokik_decisions.md"]
ROOT = Path(__file__).resolve().parents[3]
PAGE = "docs/sources/uokik_decisions.md"
SETTINGS = 'extraction:\n  kind: bulk_file\n  bulk_file:\n    files:\n      - {entity: a, manual: "uokik*.json"}\n'
OTHER = "extraction:\n  kind: bulk_file\n  bulk_file:\n    files:\n      - {entity: a, url: https://example.org/a}\n"
STEPS = [
    "1. Open https://example.org/list in a browser.",
    "2. Save the answer as `uokik_2026.json`.",
    "3. Put it into the folder `01_landing/uokik_decisions/manual/<YYYY-MM-DD>/`.",
]


def page(*steps: str, title: str = "## Own download") -> str:
    """A page with this part."""
    return "\n".join(["# UOKiK", "", "See https://example.org.", "", title, "", *steps, "", "## More", "", "1. Rest."])


def refused(text: str | None, *, settings: str = SETTINGS) -> str:
    """What the rule says about a repository with this one page."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name, body in {"ingestion/sources/uokik_decisions.yaml": settings, PAGE: text}.items():
            (root / name).parent.mkdir(parents=True)
            if body is not None:
                (root / name).write_text(body, encoding="utf-8")
        faults = importlib.import_module("ingestion.common.own_download").check_pull_request(root)
    return f"refused: {', '.join(fault.split(':')[0] for fault in faults)}" if faults else "passed"


def steps() -> str:
    """The steps on the page as the owner reads them."""
    text = (ROOT / PAGE).read_text(encoding="utf-8")
    part = re.search(r"^## Own download\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    found = re.findall(r"^\d\. .*(?:\n +\S.*)*", part[1] if part else "", re.MULTILINE)
    marks = ["https://decyzje.uokik.gov.pl/", "uokik_2026.json", "01_landing/uokik_decisions/manual/"]
    if len(found) != len(marks) or any(mark not in step for mark, step in zip(marks, found, strict=True)):
        return f"other steps: {found}"
    return f"{len(found)} steps"


def main() -> int:
    """All scenarios of SRC-004."""
    cases = Cases()
    cases.same("S-SRC-004-1", "uokik_decisions", found=steps, expected="3 steps")
    cases.same(
        "S-SRC-004-1",
        "all pages of this repository",
        found=lambda: importlib.import_module("ingestion.common.own_download").check_pull_request(ROOT),
        expected=[],
    )
    no = "refused: uokik_decisions.md"
    for words, text, expected in (
        ('no part "Own download"', page(*STEPS, title="## Download"), no),
        ("no page", None, no),
        ("two steps", page(*STEPS[:2]), no),
        ("no address", page("1. Open the list.", *STEPS[1:]), no),
        ("a file with another name", page(STEPS[0], "2. Save the answer as `list.json`.", STEPS[2]), no),
        ("the folder of another source", page(*STEPS[:2], STEPS[2].replace("uokik_", "gdos_")), no),
        ("three steps in the right order", page(*STEPS), "passed"),
    ):
        cases.same("S-SRC-004-2", words, found=lambda text=text: refused(text), expected=expected)
    cases.same(
        "S-SRC-004-2",
        "a source that is fetched by a program",
        found=lambda: refused(None, settings=OTHER),
        expected="passed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
