"""One source made again from its original files, beside the live tables (OPER-020)."""

from typing import Any

FILE = "_control/rebuild_trials.json"


def next_source(sources: list[str], trials: list[dict[str, Any]]) -> str:
    """The source that was never tried or was tried longest ago."""


def trial(source: str) -> dict[str, Any]:
    """Rebuilds and compares: {"source", "date", "equal", "rows", "minutes", "missing"}; missing holds the keys that
    the rebuilt tables do not have. The copy is removed at the end and the live tables are not touched."""


def trials() -> list[dict[str, Any]]:
    """The kept results, the oldest first."""


def main() -> int:
    """Tries the next source, keeps the result and raises one alert when it is not equal."""
