"""Scenario check of FACTS-011: for every source the detail is written down, and what a coarser way loses.

Written by the architect before the code. warehouse/observations_parts/detail.yaml is ready as an agreed file
(.assembly/agreed/warehouse/observations_parts/detail.yaml): take it over word for word. The text of the page is ready
in .assembly/proof/docs/gold-coverage.md.patch.FACTS-011. What is left to write is detail.py.

The entries of detail.yaml: `sources: {<source>: {area: ..., period: ..., sex: ..., age: ...}}`. A direction is a word,
or {loaded, offered, why, lost} when the source is loaded more coarsely than its publisher offers.

    check_pull_request(root: Path) -> list[str]
        root is the folder of the repository. "All sources" are the ingestion/sources/<source>.yaml under root whose
        `activities` hold gold.observations: the sources with statistics. Registers hold entities and have no detail
        of this kind. The faults, in the order of the sources, and of a source in the order area, period, sex, age:
            "<source>: no entry"                                    a source without an entry
            "<source>, <direction>: no entry"                       a direction is missing or empty
            "<source>, <direction>: why not <offered>?"             offered differs from loaded, and why is missing or
                                                                    empty
            "<source>, <direction>: what is lost without <offered>?"  the same for lost, when why is there
            "<source>, <direction>: the page does not say what is lost"  the text of lost does not stand in
                                                                    docs/gold-coverage.md (line ends do not matter)
            "<source>: no such source"                              an entry without a source, after all others
        offered equal to loaded, or no offered: nothing is asked. No detail.yaml under root: every source has no entry.

    python -m warehouse.observations_parts.detail
        prints one line per source of the repository in their order,
        "<source>: area <loaded>, period <loaded>, sex <loaded>, age <loaded>", then "<n> without an entry".
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any

import yaml

from ops.proof.cases import Cases

ROOT = Path(__file__).resolve().parents[3]
PROVES = [
    "warehouse/observations_parts/detail.py",
    "warehouse/observations_parts/detail.yaml",
    "docs/gold-coverage.md",
    "ingestion/sources/*",
]
LIST, PAGE = PROVES[1], PROVES[2]
FULL = {"area": "communes", "period": "month", "sex": "none", "age": "none"}
WHY, LOST = "communes only in files of the owner", "the numbers of single communes"
COARSER = {"loaded": "counties", "offered": "communes"}


def faults(entries: dict[str, Any] | None, page: str = "", sources: tuple[str, ...] = ("one",)) -> list[str]:
    """What the rule says about a repository with these sources with statistics, one register, a list and a page."""
    from warehouse.observations_parts.detail import check_pull_request

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for path in ("ingestion/sources", "docs", "warehouse/observations_parts"):
            (root / path).mkdir(parents=True)
        for name in sources:
            text = f"source_system: {name}\nactivities: [landing.{name}, gold.observations]\n"
            (root / f"ingestion/sources/{name}.yaml").write_text(text, encoding="utf-8")
        register = "source_system: a_register\nactivities: [landing.a_register]\n"
        (root / "ingestion/sources/a_register.yaml").write_text(register, encoding="utf-8")
        if entries is not None:
            (root / LIST).write_text(yaml.safe_dump({"sources": entries}), encoding="utf-8")
        (root / PAGE).write_text(page, encoding="utf-8")
        return check_pull_request(root)


def answer(area: Any, page: str = "") -> str:
    """The answer for one source with this area; the name of the source and the direction are left out."""
    found = faults({"one": {**FULL, "area": area}}, page)
    if any(not fault.startswith("one, area: ") for fault in found):
        return f"other faults: {found}"
    return "refused: " + "; ".join(fault.removeprefix("one, area: ") for fault in found) if found else "passes"


def shown() -> str:
    """The example with a reason: refused while the page is silent, passing when the page says what is lost."""
    area = {**COARSER, "why": WHY, "lost": LOST}
    if answer(area) != "refused: the page does not say what is lost":
        return f"the silent page: {answer(area)}"
    return f"{answer(area, f'| one | {LOST} |')}, loss shown"


def statistics() -> list[str]:
    """The sources with statistics of the repository."""
    found = []
    for path in sorted((ROOT / "ingestion/sources").glob("*.yaml")):
        if "gold.observations" in (yaml.safe_load(path.read_text(encoding="utf-8")).get("activities") or []):
            found.append(path.stem)
    return found


def printed() -> str:
    """The last line of the list, when every source has its line before it."""
    done = subprocess.run(
        [sys.executable, "-m", "warehouse.observations_parts.detail"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    *lines, last = done.stdout.splitlines() or [done.stderr[-300:]]
    if [line.split(": ")[0] for line in lines] != statistics():
        return f"{len(lines)} lines for {len(statistics())} sources, then: {last}"
    wrong = [line for line in lines if [part.split()[0] for part in line.split(": ")[1].split(", ")] != list(FULL)]
    return f"lines without the four directions: {wrong[:3]}" if wrong else last


def line_of(source: str) -> str:
    """The line of one source."""
    command = [sys.executable, "-m", "warehouse.observations_parts.detail"]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    return next((line for line in done.stdout.splitlines() if line.startswith(f"{source}: ")), "no line")


def repository() -> list[str]:
    """The faults of the repository as it is."""
    from warehouse.observations_parts.detail import check_pull_request

    return check_pull_request(ROOT)


def main() -> int:
    """The three scenarios of FACTS-011."""
    cases = Cases()
    one, two, three = (f"S-FACTS-011-{number}" for number in (1, 2, 3))
    cases.same(one, "counties, communes offered", found=lambda: answer(COARSER), expected="refused: why not communes?")
    cases.same(
        one,
        "an empty reason, and a reason without the loss",
        found=lambda: [answer({**COARSER, "why": " ", "lost": LOST}, LOST), answer({**COARSER, "why": WHY})],
        expected=["refused: why not communes?", "refused: what is lost without communes?"],
    )
    cases.same(two, WHY, found=shown, expected="passes, loss shown")
    cases.same(
        two,
        "a loss over two lines of the page, and sources at the finest detail",
        found=lambda: [
            answer({**COARSER, "why": WHY, "lost": LOST}, "text\nthe numbers of\nsingle communes."),
            answer("communes"),
            answer({"loaded": "communes", "offered": "communes"}),
            answer({"loaded": "communes"}),
        ],
        expected=["passes"] * 4,
    )
    cases.same(three, "the list of all sources", found=printed, expected="0 without an entry")
    cases.same(
        three,
        "a source that is loaded more coarsely in one direction",
        found=lambda: line_of("entsog"),
        expected="entsog: area country, period day, sex none, age none",
    )
    cases.same(three, "the faults of the repository", found=repository, expected=[])
    cases.same(
        three,
        "sources and directions without an entry, and an entry without a source",
        found=lambda: faults(
            {"b": {"area": "communes", "sex": "", "age": "none"}, "gone": FULL, "a_register": FULL},
            sources=("a", "b"),
        ),
        expected=[
            "a: no entry",
            "b, period: no entry",
            "b, sex: no entry",
            "a_register: no such source",
            "gone: no such source",
        ],
    )
    cases.same(three, "no list at all", found=lambda: faults(None), expected=["one: no entry"])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
