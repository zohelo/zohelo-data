"""May the values of a measure be added up? (KPI-003)"""

from pathlib import Path
from typing import NamedTuple


class Rule(NamedTuple):
    areas: bool
    time: bool
    reason: str  # why not: "a rate cannot be added up", "a state on one day cannot be added over time", "no rule" or ""


def rule(source: str, measure: str, unit: str, root: Path | None = None) -> Rule:
    """The rule for one measure (its measure_key and the unit_key of its values). Nothing stated means no."""


def refusal(rule: Rule, over: str) -> str:
    """over is "areas" or "time": "" when the total may be made, else for example
    "refused: a rate cannot be added up"."""
