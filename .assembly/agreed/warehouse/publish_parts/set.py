"""One run is one set (PUBL-003): the files of the third form, under 06_published/v3/, and the list that names them.

A step that writes files of the third form stands in steps.yaml with "after: gold.publish", before the line of this
file, and writes them so:

    with set.part("kpi") as add:
        add("kpi/births.json", body)

A part that breaks off is noted, and then main() writes no list, so readers stay with the set before."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

FOLDER = "06_published/v3/"
LIST = "06_published/v3/set.json"
HOURS = 24


def now() -> datetime:
    """The time, in UTC. main() asks it here."""


def name(file: str, body: bytes) -> str:
    """The name made from the content: the first 16 signs of its SHA-256 before the last ending. "kpi/births.json" ->
    "kpi/births.2c26b46b68ffc68f.json"."""


@contextmanager
def part(title: str) -> Iterator[Callable[[str, bytes], str]]:
    """Gives add(file, body): writes the file as FOLDER + name(file, body) and answers that key."""


def current() -> dict[str, Any]:
    """The list that readers follow now: {"version": 3, "made": "YYYY-MM-DDTHH:MM:SSZ", "files": [{"file", "name",
    "bytes", "sha256"}], "left": [{"name", "since"}]}. left: names that a list before had and when they left it. Without
    a list both are empty."""


def read(file: str) -> bytes | None:
    """The content of a file in the set that readers follow now, by its plain name ("changes.json"); None without."""


def main() -> int:
    """The last step: writes LIST with the files of this run, then removes files that no list has named for HOURS.
    Answers 1 and changes nothing when a part broke off."""
