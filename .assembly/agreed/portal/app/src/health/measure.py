"""Whether the portal can be read, and how fast its pages open (PORT-016).

A part of the portal names the addresses whose speed is measured in a file speed.yaml of its own folder below
portal/app/src, with the files of the lakehouse bucket that the page reads:

    - address: /
      files: [_control/health.json, _control/runs.json]
"""

from pathlib import Path
from typing import Any

FILE = "_control/speed.json"
# {"made": time, "months": [{"month": "2026-12", "checks": 744, "failed": 3}, ...],
#  "speed": [{"address": "/", "seconds": 1.7, "measured": "2026-12-27"}]}; months the oldest first.


def counted(kept: dict[str, Any], good: bool, now: str) -> dict[str, Any]:
    """The kept content with one more hourly check in the month of now ("2026-12-27T14:00:00Z")."""


def slowest_but_five(seconds: list[float]) -> float:
    """The 95th of 100 times in order; of another number the one below which 95 percent end, rounded up."""


def addresses(root: Path | None = None) -> list[dict[str, Any]]:
    """{"address", "files"} of every speed.yaml below portal/app/src, in the order of the files."""


def reachable() -> bool:
    """Opens the portal (the page of the sign-in counts as well) and reads a published file."""


def measure(entry: dict[str, Any]) -> list[float]:
    """100 times in seconds, from portal/app/proof/measure.mjs."""


def hourly() -> int:
    """The step portal.readable: one more check in FILE."""


def weekly() -> int:
    """The step portal.speed: the newest time of every address in FILE; one that breaks keeps its old time."""
