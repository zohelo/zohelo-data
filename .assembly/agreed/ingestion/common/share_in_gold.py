"""How much of every approved source is in Gold (SRC-005)."""

from typing import Any

FILE = "_control/share_in_gold.json"  # in the bucket of the lakehouse: the list that all_shares gives


def share(source: str, loaded: list[str], in_gold: list[str], left_out: dict[str, str]) -> dict[str, Any]:
    """{"source", "loaded", "in_gold", "left_out", "without_reason", "percent", "complete", "text"} from the names of
    the series. loaded, in_gold: numbers; left_out: reason to number, for series that are loaded and not in Gold;
    without_reason: the names of the others that are not in Gold, in their order. The input left_out: series to its
    written reason. percent is in_gold of what is not left out, rounded down; None when nothing is loaded, 100 when all
    of it is left out. A name in Gold that is not loaded any more does not count. text is one of
        "nothing loaded"
        "100 percent"
        "100 percent, left out: 10 (text, not a number)"      two reasons: "left out: 10 (a), 2 (b)", the largest first
        "90 percent, 10 without a reason"
        "80 percent, left out: 5 (secret), 10 without a reason" """


def all_shares() -> list[dict[str, Any]]:
    """The share of every approved source of the register, by source_system (each once, in their order; an entry without
    one stands under its id), read from the names of the files of the store and not from the values. What is counted:
    - a source of SOURCES of warehouse/observations_parts/settings.py: its blocks. Loaded: silver_blocks, where a
      declared table that is not there or empty is no block; in Gold: the blocks of its measures table. A block is in
      Gold with all series that no reason names (FACTS-004). Left out: the blocks that gold.observations_rejected holds
      with "excluded: <reason>".
    - any other source: the Silver tables of ingestion/sources/<source>.yaml that hold rows. In Gold: those that a
      program under warehouse/models/gold or warehouse/models/gold_stage names with ref(), when the table of that
      program (its file name without "poc_") holds rows."""


def main() -> int:
    """Keeps all_shares() in FILE and prints one line per source, "<source>: <text>"."""
