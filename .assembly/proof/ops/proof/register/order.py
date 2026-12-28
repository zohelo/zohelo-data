"""Scenario check of SRC-006: one ordered list of what comes next.

Written by the architect before the code. The names stand in .assembly/agreed/ingestion/common/order.py.
What it relies on:

    ingestion/common/order.yaml   finished list, waits in .assembly/proof/ until the issue is done; copy it as it stands
    ingestion/common/steps.yaml   sources.order: {run: "ingestion.common.order:main", after: sources.share_in_gold}
    the list of shares            that of share_in_gold.py (SRC-005): "source", "loaded", "without_reason", "complete"
"""

from __future__ import annotations

import importlib
from pathlib import Path
import shutil
import tempfile
from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import ROOT

PROVES = ["ingestion/common/order.py", "ingestion/common/order.yaml", "ingestion/common/steps.yaml"]
LIST = "ingestion/common/order.yaml"
FULL = {"domains": ["labour"], "entities": ["person-aggregate", "powiat"]}  # a question, areas, a kind of high value
NONE = {"domains": ["society"], "entities": ["country"]}


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ingestion.common.order")


def entry(source: str, words: dict[str, Any], **more: Any) -> dict[str, Any]:
    """One entry of the register."""
    return {"id": source.upper(), "source_system": source, "status": "approved", **words, **more}


def share(source: str, left: int, loaded: int = 100) -> dict[str, Any]:
    """The share of a source with so many series that have no reason."""
    names = [f"s{number:02}" for number in range(1, left + 1)]
    return {"source": source, "loaded": loaded, "without_reason": names, "complete": bool(loaded) and not left}


def ask(name: str, *given: Any) -> Any:
    """The answer of a function for a small repository with one page about a domain."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "docs/domains").mkdir(parents=True)
        (root / "docs/domains/labour.md").write_text("# Labour\n\n## 6. Audience and questions\n\nWho works?\n")
        (root / "docs/domains/health.md").write_text("# Health\n\n## 1. Scope\n\nNothing asked yet.\n")
        (root / "ingestion/common").mkdir(parents=True)
        shutil.copy(next(path for path in (ROOT / LIST, ROOT / ".assembly/proof" / LIST) if path.exists()), root / LIST)
        return getattr(program(), name)(*given, root)


def points(domains: list[str], entities: list[str]) -> str:
    """The three points and their sum, as the list shows them."""
    found = ask("points", {"domains": domains, "entities": entities})
    three = [found[name] for name in ("question", "areas", "high_value")]
    return f"{three[0]} + {three[1]} + {three[2]} = {sum(three)}"


def listed(entries: list[dict[str, Any]], shares: list[dict[str, Any]]) -> list[str]:
    """The sources of the list in their order."""
    lines = ask("order", entries, shares)
    if [line["place"] for line in lines] != list(range(1, len(lines) + 1)):
        return [f"places {[line['place'] for line in lines]}"]
    return [line["source"] for line in lines]


def first() -> str:
    """Two sources with 2 points each: which stands first."""
    two = {"domains": ["labour"], "entities": ["country"]}  # a question and statistics
    names = listed([entry("a", two), entry("b", two)], [share("a", 90), share("b", 10)])
    return {("b", "a"): "10 first", ("a", "b"): "90 first"}.get(tuple(names), str(names))


def absent(left: int = 5, **more: Any) -> str:
    """Whether a source is on the list beside another one."""
    names = listed([entry("a", FULL, **more), entry("b", NONE)], [share("a", left), share("b", 1)])
    return "not listed" if names == ["b"] else str(names)


def main() -> int:
    """All scenarios of SRC-006."""
    cases = Cases()
    one = "S-SRC-006-1"
    two = "S-SRC-006-2"
    three = "S-SRC-006-3"
    for words, domains, entities, expected in (
        ("yes, yes, yes", ["labour"], ["powiat"], "1 + 1 + 1 = 3"),
        ("a question and statistics", ["society", "labour"], ["country"], "1 + 0 + 1 = 2"),
        ("a subject whose page has no questions", ["health"], ["voivodeship"], "0 + 1 + 0 = 1"),
        ("a subject without a page", ["environment"], ["country"], "0 + 0 + 1 = 1"),
        ("a kind of high value by its object", ["housing"], ["building"], "0 + 1 + 1 = 2"),
        ("none", ["society"], ["country"], "0 + 0 + 0 = 0"),
    ):
        cases.same(one, words, found=lambda d=domains, e=entities: points(d, e), expected=expected)
    cases.same(two, "2 and 2 points; 10 and 90 series left", found=first, expected="10 first")
    several = [entry("d", NONE), entry("c", FULL), entry("b", FULL), entry("a", FULL)]
    left = [share("a", 0, loaded=0), share("b", 7), share("c", 7), share("d", 1)]
    cases.same(
        two,
        "points first, then the name; nothing loaded comes after every number",
        found=lambda: listed(several, left),
        expected=["b", "c", "a", "d"],
    )
    cases.same(three, "100 percent", found=lambda: absent(0), expected="not listed")
    cases.same(three, "waits", found=lambda: absent(waits_for="permission", since="2026-12-22"), expected="not listed")
    cases.same(three, "has ended", found=lambda: absent(ended="2026-06-30"), expected="not listed")
    cases.same(three, "is parked", found=lambda: absent(status="parked"), expected="not listed")
    cases.same(
        three,
        "two entries with one source stand there once",
        found=lambda: listed([entry("a", NONE), {**entry("a", FULL), "id": "A-2"}, entry("b", NONE)], left[:2]),
        expected=["a", "b"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
