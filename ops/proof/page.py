"""Reads a document as a person does: its headings, tables, numbered steps and the names it gives.

from ops.proof.page import Page

page = Page("docs/privacy.md")
page.part("What is kept about persons")     the text below this heading
page.lost()                                 names of files, workflows and programs that lead nowhere
"""

from __future__ import annotations

from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[2]
LATER = re.compile(r"from #\d+ on")
LINK = re.compile(r"\]\(([^)\s]+)\)")
FILE = re.compile(
    r"(?<![\w./-])((?:\.github|docs|ops|ingestion|warehouse|portal)/"
    r"[\w./-]*\w\.(?:py|yml|yaml|md|csv|json))\b"
)


def anchor(heading: str) -> str:
    """The word that GitHub makes from a heading for links."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


class Page:
    """One document, by its path in the repository."""

    def __init__(self, path: str) -> None:
        self.path = ROOT / path
        self.text = self.path.read_text(encoding="utf-8")

    def headings(self, level: int = 2) -> list[str]:
        """The headings of this level, in their order."""
        return re.findall(rf"^{'#' * level} (.+)$", self.text, re.MULTILINE)

    def part(self, heading: str) -> str:
        """The text from this heading of the second level to the next one."""
        found = re.search(rf"^## {re.escape(heading)}$\n(.*?)(?=^## |\Z)", self.text, re.MULTILINE | re.DOTALL)
        assert found, f'no heading "{heading}"'
        return found[1]

    def lost(self, also: tuple[str, ...] = ()) -> list[str]:
        """The names that lead nowhere: links inside the repository, files, workflows of GitHub and programs behind
        "script=". A sentence with "from #<number> on" speaks of something that comes later and is left out."""
        plain = " ".join(sentence for sentence in self._sentences() if not LATER.search(sentence))
        lost = [name for name in FILE.findall(LINK.sub("]", plain)) if not (ROOT / name).exists()]
        lost += [target for target in LINK.findall(plain) if not self._leads(target)]
        lost += [f"script={name}" for name in re.findall(r"script=([a-z_]+)", plain) if not self._program(name)]
        known = {str(yaml.safe_load(file.read_text())["name"]) for file in (ROOT / ".github/workflows").glob("*.yml")}
        lost += [name for name in re.findall(r'the workflow "([^"]+)"', plain) if name not in known]
        return sorted({name for name in lost if name not in also})

    def _sentences(self) -> list[str]:
        """The sentences, each on one line. A step of a list ends one too."""
        joined = re.sub(r"\n(?!\n|\s*(?:\d+\.|[-|*#])\s?)\s*", " ", self.text)
        return [sentence for line in joined.splitlines() for sentence in re.split(r"(?<=[.:]) (?=[A-Z])", line)]

    def _leads(self, target: str) -> bool:
        workflow = re.fullmatch(r"https://github\.com/zohelo/zohelo-data/actions/workflows/([\w.-]+)", target)
        if workflow:
            return (ROOT / ".github/workflows" / workflow[1]).exists()
        if "://" in target:
            return True
        name, _, place = target.partition("#")
        file = (self.path.parent / name).resolve() if name else self.path
        if not file.exists():
            return False
        titles = re.findall(r"^#+ (.+)$", file.read_text(encoding="utf-8"), re.MULTILINE) if place else []
        return not place or place in {anchor(title) for title in titles}

    @staticmethod
    def _program(name: str) -> bool:
        return (ROOT / "ops" / f"{name}.py").exists() or name in (ROOT / ".github/workflows/ops.yml").read_text()


def rows(text: str) -> list[list[str]]:
    """The rows of the first table of a text, without its head."""
    lines = re.search(r"(?:^\|.*\|$\n?)+", text, re.MULTILINE)
    assert lines, "no table"
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[0].splitlines()[2:]]


def numbered(text: str) -> list[str]:
    """The numbered steps of a text, each with its lines below. The numbers must be 1, 2, 3 and so on."""
    found = re.findall(r"^(\d+)\. (.*(?:\n(?: +\S.*|(?=\n +\S)))*)", text, re.MULTILINE)
    assert [int(number) for number, _ in found] == list(range(1, len(found) + 1)), "the numbers of the steps are wrong"
    return [re.sub(r"\s+", " ", step) for _, step in found]
