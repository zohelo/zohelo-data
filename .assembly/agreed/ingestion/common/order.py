"""The sources that are not complete, in the order in which they come next (SRC-006)."""

from pathlib import Path
from typing import Any

FILE = "_control/order.json"  # in the bucket of the lakehouse: the list that order gives


def points(entry: dict[str, Any], root: Path) -> dict[str, int]:
    """{"question", "areas", "high_value"}, each 0 or 1, for one entry of the register. The words stand in order.yaml.
    question: one of the "domains" of the entry has a page docs/domains/<domain>.md with a section about its questions
    areas: one of the "entities" is in the list areas
    high_value: one of the "domains" or "entities" is in one of the six lists of high_value"""


def order(entries: list[dict[str, Any]], shares: list[dict[str, Any]], root: Path) -> list[dict[str, Any]]:
    """One line per approved source with a share (share_in_gold.py) that is not complete, does not wait for others and
    has not ended ("waits_for" and "ended" in the register, SRC-003):
        {"place": 1, "source": "gus_bdl", "question": 1, "areas": 1, "high_value": 1, "sum": 3, "left": 10,
         "next": "put 10 series into Gold or write the reason: a, b, c and 7 more"}
    The highest sum first, then the smallest left, then by name. left: how many series have no reason; None when
    nothing is loaded, which comes after every number, with next "load the source". next names at most three series.
    Of two entries with one source each point counts when one of them has it."""


def main() -> int:
    """Reads _control/share_in_gold.json, keeps the order in FILE and prints one line per source:
    "1. gus_bdl: 1 + 1 + 1 = 3; put 10 series into Gold or write the reason: a, b, c and 7 more"."""
