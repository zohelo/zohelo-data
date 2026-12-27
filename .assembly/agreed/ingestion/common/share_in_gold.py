"""How much of every approved source is in Gold (SRC-005)."""

from typing import Any


def share(source: str, loaded: list[str], in_gold: list[str], left_out: dict[str, str]) -> dict[str, Any]:
    """{"source", "loaded", "in_gold", "left_out", "without_reason", "percent", "complete", "text"} from the names of
    the series. left_out: series to its written reason. percent is of what is not left out, rounded down; None when
    nothing is loaded. text for example "100 percent, left out: 10 (text, not a number)"."""


def all_shares() -> list[dict[str, Any]]:
    """The share of every approved source, read from the store."""


def main() -> int:
    """Keeps the shares in _control/share_in_gold.json and prints one line per source."""
