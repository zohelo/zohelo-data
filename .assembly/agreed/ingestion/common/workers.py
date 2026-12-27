"""Parallel workers of which one may stop (LOAD-004)."""

from collections.abc import Callable
from typing import Any

START_METHOD = "spawn"


def run(work: Callable[[Any], Any], items: list[Any], workers: int, deadline: float | None = None) -> dict[str, Any]:
    """Runs work(item) for every item in new processes; work stands at the top level of its module.

    {"done": {item: answer}, "refused": {item: reason}, "left": [items]}. An item whose worker stops is tried once
    more alone; stopped twice, it is refused with "worker stopped twice (signal 11)". An error of work itself refuses
    the item with the text of the error. deadline is a time of time.monotonic(); what was not begun by then is left."""
