"""How far a first load is (FETCH-010), kept in _control/state/parts_<source>.json of the bucket of the lakehouse."""

from collections.abc import Iterable
from typing import Any

STATE = "_control/state/parts_{source}.json"


def begin(source: str, listed: list[str], stored: Iterable[str]) -> list[str]:
    """The listed parts that are not stored, in the order of the list; prints "gus_bdl: 2,023 planned"."""


def end(source: str, listed: list[str], before: Iterable[str], after: Iterable[str]) -> int:
    """Keeps {"source": ..., "parts": {"stored": 400, "of": 2423}, "missing": [names], "complete": ...} and prints
    "gus_bdl: 400 of 2,423 parts stored". "complete" stays as it was, "" when there was none.
    1 with "failed: no part stored in this run" when parts are missing and none of them came since `before`, else 0."""


def state(source: str) -> dict[str, Any]:
    """The kept file, {} when there is none."""
