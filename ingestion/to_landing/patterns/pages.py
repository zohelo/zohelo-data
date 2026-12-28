"""Reading a list again when it changed while it was read: a list is kept only when every item is there once.

A list split in pages can change between two pages: an item comes twice, one is missing, or the total moves.
Such a read is repeated from page 1, at most MAX_READS times. A list that is still not whole after the last
read fails with its counts, so nothing partial is stored.
"""

from __future__ import annotations

from collections.abc import Callable

MAX_READS = 3
Read = tuple[list[bytes], list[str], int]


def read_until_whole(label: str, read_once: Callable[[], Read]) -> list[bytes]:
    """The pages of one list once every item is there once; otherwise read again, at most MAX_READS times."""
    for number in range(1, MAX_READS + 1):
        pages, numbers, total = read_once()
        distinct = len(set(numbers))
        if pages and len(numbers) == total and distinct == total:
            return pages
        if number < MAX_READS:
            print(f"{label}: new read {number + 1}, {distinct} of {total} notices distinct so far")
    raise RuntimeError(f"{label}, {distinct} of {total} after {MAX_READS} reads")
