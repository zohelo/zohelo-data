"""Lines left out of a file reduced before Landing: a line with another number of fields than the header.

The reduction of a source calls ``leave_out`` for each such line and ``receipt`` once the whole file is read.
The receipt names the lines left out by their numbers; a file with more than ``LIMIT`` of them is refused.
The messages hold the number of a line and its count of fields, never its content.
"""

from __future__ import annotations

from typing import Any

LIMIT = 10  # broken lines a file may hold and still be stored; with one more it is refused

FOUND: list[int] = []  # numbers of the lines left out of the file being reduced (see start)


def start() -> None:
    """Forget the lines of the previous file; call before each file is reduced."""
    FOUND.clear()


def leave_out(number: int, fields: int, width: int) -> None:
    """Count line ``number`` as left out and print its number and fields, never its content."""
    FOUND.append(number)
    print(f"line {number}: {fields} of {width} fields", flush=True)


def receipt() -> dict[str, Any]:
    """The receipt entry for the lines left out (``{}`` when none); raises when there are more than ``LIMIT``."""
    if len(FOUND) > LIMIT:
        raise RuntimeError(f"refused: {len(FOUND)} broken lines, the limit is {LIMIT}")
    if not FOUND:
        return {}
    return {"left_out": {"count": len(FOUND), "lines": list(FOUND)}}
