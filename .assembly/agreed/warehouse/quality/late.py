"""Late means the publisher has news we do not have, or silence is too long (QUAL-003)."""

from typing import Any

FILE = "_control/state/late.json"  # a JSON list of the entries below, in the lakehouse bucket


def state(source: str, newest: str, silence: int, today: str, mark: str = "", dataset: str = "") -> dict[str, Any]:
    """{"source", "dataset", "state", "since", "days", "reason"}; state is "good", "late" or "ended".

    newest and today: "YYYY-MM-DD". since: the day after which the source is late, or the day it ended, else "".
    days: how many days it is late, else 0. mark: what the publisher says, "discontinued 2026-06-30" or
    "replaced by nama_10_x"; a replaced dataset is "ended" and the reason holds the new name."""


def main(today: str = "") -> int:
    """The step quality.late, once a day."""
