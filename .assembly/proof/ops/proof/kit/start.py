"""Scenario check of KITS-008: starter notebook and reading list.

Written by the architect, who also writes the notebook and the list (label for-architect). The cells of the notebook run
here one after the other without Jupyter; what they display is collected. The links of the list are followed over the
internet: a link is broken when the server says that there is nothing (404 or 410) or DOI does not know it. A server
that does not answer or refuses programs says nothing about the link."""

from __future__ import annotations

from collections.abc import Sequence
import contextlib
import io
import json
import re
from typing import Any

import requests

from ops.proof import kit_files
from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in

PROVES = ["docs/research-kit/start.ipynb", "docs/research-kit/reading.md"]
PAGES = kit_files.ROOT / "docs" / "research-kit"
ENTRY = re.compile(r"^- \*\*(?P<title>[^*]+)\*\* \((?P<year>\d{4})\)\. (?P<sentence>[A-Z].+?\.) (?P<link>https://\S+)$")


def run(book: Sequence[str] = kit_files.BOOK) -> str:
    """All cells with a sample kit: how many pictures, or what stopped it."""
    notebook = json.loads((PAGES / "start.ipynb").read_text(encoding="utf-8"))
    cells = ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]
    if any(cell.get("outputs") for cell in notebook["cells"]):
        return "the notebook is saved with its results"
    shown: list[Any] = []
    names: dict[str, Any] = {"__name__": "__main__"}
    rate = kit_files.months([5.0 + n % 3 for n in range(24)])
    with (
        kit_files.folder(),
        stand_in("IPython.display", SVG=lambda data: ("picture", data), display=shown.append),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        kit_files.save("kit.zip", kit_files.table({"rate": rate, "wages": rate * 2}), book)
        try:
            for cell in cells:
                exec(compile(cell, "start.ipynb", "exec"), names)
        except SystemExit as stop:
            return str(stop)
        except Exception as error:
            return f"1 error: {type(error).__name__}: {error}"
    pictures = [one[1] for one in shown if isinstance(one, tuple) and kit_files.lines(one[1])]
    return f"0 errors, {len(pictures)} picture{'' if len(pictures) == 1 else 's'}"


def entries() -> list[str]:
    """The lines of the list; every one must have title, year, one sentence and a link."""
    lines = [line for line in (PAGES / "reading.md").read_text(encoding="utf-8").splitlines() if line.startswith("- ")]
    wrong = [line for line in lines if not (found := ENTRY.match(line)) or re.search(r"[.!?] [A-Z]", found["sentence"])]
    if wrong or len(lines) < 5:
        raise ValueError(f"{len(lines)} entries, not whole: {wrong}")
    return [line.rsplit(" ", 1)[1] for line in lines]


def broken(link: str) -> bool:
    """Is there nothing behind the link?"""
    doi = link.startswith("https://doi.org/")
    address = link.replace("https://doi.org/", "https://doi.org/api/handles/") if doi else link
    try:
        with requests.get(address, timeout=20, stream=True) as answer:
            return answer.status_code in (404, 410)
    except requests.RequestException:
        return False


def main() -> int:
    """All scenarios of KITS-008."""
    cases = Cases()
    one, two, three = (f"S-KITS-008-{number}" for number in range(1, 4))
    cases.same(one, "sample kit", found=run, expected="0 errors, 1 picture")
    for name in kit_files.BOOK:
        rest = [column for column in kit_files.BOOK if column != name]
        cases.same(two, f"no {name}", found=lambda rest=rest: run(rest), expected=f"column {name} is missing")
    expected = "column unit is missing"
    no_unit = [column for column in kit_files.BOOK if column != "unit"]
    cases.same(two, "the words", found=lambda: run(no_unit), expected=expected)
    links = lambda: f"{sum(broken(link) for link in entries())} broken"  # noqa: E731
    cases.same(three, "all entries", found=links, expected="0 broken")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
