"""Scenario check of DOCS-011: the last documents name no document that will be removed.

Written by the architect before the change. Both texts are prepared and are not written here.
"""

from __future__ import annotations

from pathlib import Path
import re

from ops.proof.cases import Cases

PROVES = ["docs/architecture/zohelo-data.md", "ops/README.md"]
ROOT = Path(__file__).resolve().parents[3]
# As a path (docs/team.md), as a link from the same or another folder ((team.md), (../team.md)).
OLD = re.compile(r"(?:\bdocs/|\]\((?:\.\./)*(?:docs/)?)(?:team\.md|playbook\.md|standards\b|gold-poc\.md)")
TOOLS = re.compile(r"^\| `(?:project|release_notes)` \||runs `(?:project|release_notes)|release notes", re.MULTILINE)


def search(name: str, old: re.Pattern[str]) -> str:
    """What stands in one document, with the number of its line."""
    text = (ROOT / name).read_text(encoding="utf-8")
    found = [f"line {text.count(chr(10), 0, match.start()) + 1}: {match.group(0)}" for match in old.finditer(text)]
    return f"{len(found)} links" + "".join(f", {place}" for place in found)


def main() -> int:
    """The scenario of DOCS-011 for each document."""
    cases = Cases()
    for name in (*PROVES, "docs/decisions.md"):
        cases.same("S-DOCS-011-1", f"search in {name}", found=lambda name=name: search(name, OLD), expected="0 links")
    for name in PROVES:
        cases.same(
            "S-DOCS-011-1",
            f"the removed programs in {name}",
            found=lambda name=name: search(name, TOOLS),
            expected="0 links",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
