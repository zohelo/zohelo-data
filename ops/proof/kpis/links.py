"""Scenario check of KPI-018 and KPI-019: no document about a subject names a document that will be removed."""

from __future__ import annotations

from pathlib import Path
import re
import sys

PROVES = ["docs/domains/*.md"]
ROOT = Path(__file__).resolve().parents[3]
FOLDER = ROOT / "docs" / "domains"
NAMES = sorted(path.name for path in FOLDER.glob("*.md"))
# Written as docs/team.md, as a link from this folder (../team.md), or as the name of the file alone.
OLD = re.compile(r"\bteam\.md\b|\bplaybook(?:\.md)?\b|\bdocs/standards\b|\.\./standards\b", re.IGNORECASE)
EXPECTED = "0 matches"
# The two documents of KPI-019; all others belong to KPI-018.
LAST = {"labour.md", "population.md"}


def search(name: str) -> str:
    """What the search finds in one document, in the words of the issue."""
    path = FOLDER / name
    if not path.is_file():
        return "the document is missing"
    lines = path.read_text(encoding="utf-8").splitlines()
    found = [f"line {number}: {match.group(0)}" for number, line in enumerate(lines, 1) for match in OLD.finditer(line)]
    return f"{len(found)} matches" + "".join(f", {place}" for place in found)


def main() -> int:
    """Search every document and print one line for each."""
    failed = 0
    for name in NAMES:
        found = search(name)
        right = found == EXPECTED
        failed += not right
        print(f"{'ok' if right else 'FAILED'} {'S-KPI-019-1' if name in LAST else 'S-KPI-018-1'} docs/domains/{name}")
        if not right:
            print(f"  expected {EXPECTED}, found {found}")
    print(f"{len(NAMES)} cases, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
