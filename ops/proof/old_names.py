"""Proves that settings and documents name a table as it is called now: for the issues that follow a new table name.

    from ops.proof.old_names import Text, prove

    raise SystemExit(prove("SRC-013", OLD, TEXTS, results=("0 matches", "named")))

A model keeps the name of its file when its table gets another name. So the name of a file (`gold/teryt_locality.sql`)
and the limit of rows, which stands under that name (`teryt_locality: {rows: 153000}`), are no old name of a table.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import re

import yaml

from ops.proof.cases import Cases
from ops.proof.store import ROOT


@dataclass(frozen=True)
class Text:
    """One file: the names that stand in it afterwards; for settings also the tables and limits that it keeps."""

    names: Iterable[str]
    tables: Iterable[str] = ()
    limits: Mapping[str, int] = field(default_factory=dict)


def left(path: str, old: Iterable[str]) -> str:
    """How often a file still names one of the old tables."""
    names = "|".join(re.escape(name) for name in old)
    text = (ROOT / path).read_text(encoding="utf-8")
    found = re.findall(rf"(?<![/\w])(?:gold\.)?(?:{names})\b(?!: \{{rows)", text)
    return f"{len(found)} matches" + (f": {sorted(set(found))}" if found else "")


def named(path: str, wanted: Text) -> str:
    """Whether a file has the names of now. Settings say them in their list `gold`, each once."""
    text = (ROOT / path).read_text(encoding="utf-8")
    if not path.endswith(".yaml"):
        lacking = [name for name in wanted.names if not re.search(rf"(?<![/\w]){re.escape(name)}\b", text)]
        return f"not named: {lacking}" if lacking else "named"
    listed = yaml.safe_load(text)["gold"]
    lacking = [name for name in wanted.names if listed.count(name) != 1]
    return f"not listed once: {lacking}" if lacking else "named"


def lost(path: str, wanted: Text) -> list[str]:
    """What settings no longer say although it has nothing to do with the new names."""
    said = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
    limits = {name: entry["rows"] for name, entry in said["full_rebuild"].items()}
    return [name for name in wanted.tables if name not in said["gold"]] + [
        f"{name}: {limits.get(name)}" for name, rows in wanted.limits.items() if (limits.get(name) or 0) < rows
    ]


def prove(
    issue: str,
    old: Iterable[str],
    texts: Mapping[str, Text],
    results: tuple[str, str],
    gone: Mapping[str, Iterable[str]] | None = None,
) -> int:
    """All cases of one issue. `results`: the results of its two examples. `gone`: for a file, the removed models whose
    limit of rows goes too."""
    cases = Cases()
    one, two = f"S-{issue}-1", f"S-{issue}-2"
    for path, wanted in texts.items():
        cases.same(one, f"old names in {path}", found=lambda path=path: left(path, old), expected=results[0])
        cases.same(two, f"the names of now in {path}", found=lambda p=path, w=wanted: named(p, w), expected=results[1])
        if wanted.tables or wanted.limits:
            cases.same(two, f"the rest of {path}", found=lambda p=path, w=wanted: lost(p, w), expected=[])
    for path, models in (gone or {}).items():
        cases.same(one, f"limits of removed models in {path}", found=lambda p=path, m=models: _kept(p, m), expected=[])
    return cases.end()


def _kept(path: str, models: Iterable[str]) -> list[str]:
    limits = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))["full_rebuild"]
    return [name for name in models if name in limits]
