"""May the values of a measure be added up? (KPI-003)

The list indicator_additivity states it for a pattern of measure keys, and the longest pattern that fits counts. Shares,
rates and indices never are added up, whatever is stated. Nothing stated means no.
"""

from __future__ import annotations

import csv
from pathlib import Path
import re
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[2]
LISTS = "warehouse/seed_rows"


class Rule(NamedTuple):
    """Whether the values may be added up."""

    areas: bool
    time: bool
    reason: str  # why not: "a rate cannot be added up", "a state on one day cannot be added over time", "no rule" or ""


RATE = Rule(areas=False, time=False, reason="a rate cannot be added up")
NOTHING = Rule(areas=False, time=False, reason="no rule")
STATED = {
    "additive": Rule(areas=True, time=True, reason=""),
    "semi_additive_time": Rule(areas=True, time=False, reason="a state on one day cannot be added over time"),
    "non_additive": RATE,
}


def rule(source: str, measure: str, unit: str, root: Path | None = None) -> Rule:
    """The rule for one measure (its measure_key and the unit_key of its values). Nothing stated means no."""
    base = root or ROOT
    if any(row["unit_key"] == unit and row["is_rate"] == "true" for row in _rows("unit", base)):
        return RATE
    stated = {
        row["measure_key_pattern"]: row["additivity"]
        for row in _rows("indicator_additivity", base)
        if row["source_system"] == source
    }
    fitting = [pattern for pattern in stated if not pattern or like_regex(pattern).fullmatch(measure)]
    return STATED.get(stated[max(fitting, key=len)], NOTHING) if fitting else NOTHING


def refusal(rule: Rule, over: str) -> str:
    """over is "areas" or "time": "" when the total may be made, else for example
    "refused: a rate cannot be added up"."""
    allowed = {"areas": rule.areas, "time": rule.time}[over]
    return "" if allowed else f"refused: {rule.reason}"


def _rows(name: str, root: Path) -> list[dict[str, str]]:
    """The rows of a list, from every file of its folder."""
    rows: list[dict[str, str]] = []
    for path in sorted((root / LISTS / name).glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as file:
            rows += csv.DictReader(file)
    return rows


def like_regex(pattern: str) -> re.Pattern[str]:
    """A LIKE pattern as a regular expression (`%` any text, `_` any character)."""
    return re.compile("".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in pattern), re.S)


def like_covers(outer: str, inner: str) -> bool:
    """True when every measure key the LIKE pattern ``inner`` matches is matched by ``outer`` (conservative: False when
    that cannot be told simply). '' matches every measure (indicator_additivity's empty pattern)."""
    if outer in ("", "%") or outer == inner:
        return True
    if "%" not in inner:  # a single key (an `_` in it is the key's own underscore)
        return bool(like_regex(outer).fullmatch(inner))
    if outer.endswith("%") and "%" not in outer[:-1]:
        head = outer[:-1]
        prefix = inner.split("%", 1)[0]
        return len(prefix) >= len(head) and all(o == "_" or o == c for o, c in zip(head, prefix, strict=False))
    return False


def like_meets(first: str, second: str) -> bool:
    """True when some measure key may match both LIKE patterns (conservative: True when that cannot be ruled out)."""
    if first in ("", "%") or second in ("", "%"):
        return True
    if "%" not in first:
        return bool(like_regex(second).fullmatch(first))
    if "%" not in second:
        return bool(like_regex(first).fullmatch(second))
    a, b = first.split("%", 1)[0], second.split("%", 1)[0]
    return all(x == y or "_" in (x, y) for x, y in zip(a, b, strict=False))


def pattern_additivity(source: str, pattern: str, declared: list[dict[str, Any]]) -> set[str]:
    """The additivity values the measures of one kpi_measure pattern may get from the declared rows of its source:
    the longest declared pattern that covers it, and every longer one that may reach some of its measures; 'unknown'
    when no declared pattern covers it (gold.dim_indicator then says non_additive or unknown)."""
    rows = [r for r in declared if r["source_system"] == source]
    covering = [r for r in rows if like_covers(r["measure_key_pattern"] or "", pattern)]
    if not covering:
        return {"unknown"}
    best = max(covering, key=lambda r: len(r["measure_key_pattern"] or ""))
    found = {best["additivity"]}
    for row in rows:
        other = row["measure_key_pattern"] or ""
        if len(other) > len(best["measure_key_pattern"] or "") and like_meets(other, pattern):
            found.add(row["additivity"])
    return found
