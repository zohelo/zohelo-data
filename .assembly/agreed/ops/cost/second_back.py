"""Reads the second copy back (STORE-009). What lies there stands in ops/cost/second_copy.py.

    python -m ops.cost.second_back test
    python -m ops.cost.second_back back <source> <folder>"""

from datetime import datetime

PART = 64 * 1024 * 1024  # no more bytes than this are asked from Google Drive at once


def now() -> datetime:
    """The time, in UTC. The program asks it here."""


def main(arguments: list[str] | None = None) -> int:
    """test: reads one entry and prints "1 file read back, equal" or "1 file read back, not equal"; always 0.

    All entries stand in the order of the names of their indexes and of their place in them; the one in turn has the
    number (year * 12 + month) modulo their count. When the field "test" of _control/state/second_copy.json says
    "equal": false, the entry with its "key" is read instead, as long as an index names it. Afterwards the field is
    {"day": "YYYY-MM-DD", "key", "equal"}; the other fields of the file stay. Without an entry it prints "the second
    copy is empty" and changes nothing.

    back: writes each file and receipt of the source to <folder>/<key>, prints "<n> files, <n> receipts" and answers 0.
    Texts with the answer 1: "no files of <source> in the second copy"; "missing: <key>" for a receipt whose content no
    index names or that is not equal (the others are written)."""
