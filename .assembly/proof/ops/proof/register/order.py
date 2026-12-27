"""Scenario check of SRC-006: one ordered list of what comes next.

Written by the architect before the code. The names stand in .assembly/agreed/ingestion/common/order.py.
What it relies on:

    ingestion/common/order.yaml   finished list, waits in .assembly/proof/ until the issue is done; copy it as it stands
    ingestion/common/steps.yaml   sources.order: {run: "ingestion.common.order:main", after: sources.share_in_gold}
    the list of shares            that of share_in_gold.py (SRC-005): "source", "loaded", "without_reason", "complete"
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
import shutil
import tempfile
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.memory import Memory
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


def one_line(left: int, loaded: int = 100) -> dict[str, Any]:
    """The only line of a list."""
    (line,) = ask("order", [entry("a", FULL)], [share("a", left, loaded)])
    return dict(line)


def shown() -> str:
    """Whether a line has everything."""
    line = one_line(5)
    names = ["place", "source", "question", "areas", "high_value", "sum", "left", "next"]
    good = list(line) == names and line["sum"] == 3 and line["left"] == 5 and line["next"]
    return "3 points, sum, next step" if good else str(line)


def step() -> Any:
    """How the list is started."""
    steps = yaml.safe_load((ROOT / "ingestion/common/steps.yaml").read_text(encoding="utf-8"))
    return steps["sources.order"], "sources.share_in_gold" in steps


def printed() -> tuple[Any, ...]:
    """The program on the real register, with one source that is not complete."""
    text = io.StringIO()
    shares = [share("gus_bdl", 4), share("bis", 0)]
    with Memory({"_control/share_in_gold.json": shares}) as memory, contextlib.redirect_stdout(text):
        code = program().main()
        kept = [(line["place"], line["source"], line["sum"]) for line in memory.json("_control/order.json")]
    return code, kept, text.getvalue().strip()


def main() -> int:
    """All scenarios of SRC-006."""
    cases = Cases()
    one, two, three, four = (f"S-SRC-006-{number}" for number in range(1, 5))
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
    cases.same(four, "1 line", found=shown, expected="3 points, sum, next step")
    for words, given, expected in (
        ("4 left", (4,), "put 4 series into Gold or write the reason: s01, s02, s03 and 1 more"),
        ("2 left", (2,), "put 2 series into Gold or write the reason: s01, s02"),
        ("1 left", (1,), "put 1 series into Gold or write the reason: s01"),
        ("nothing loaded", (0, 0), "load the source"),
    ):
        cases.same(four, words, found=lambda g=given: one_line(*g)["next"], expected=expected)
    cases.same(four, "nothing loaded: no number", found=lambda: one_line(0, 0)["left"], expected=None)
    line = "1. gus_bdl: 1 + 1 + 1 = 3; put 4 series into Gold or write the reason: s01, s02, s03 and 1 more"
    cases.same(four, "kept and printed", found=printed, expected=(0, [(1, "gus_bdl", 3)], line))
    cases.same(
        four,
        "the step",
        found=step,
        expected=({"run": "ingestion.common.order:main", "after": "sources.share_in_gold"}, True),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
