"""How long a form of the published files lives (PUBL-008): 90 days after a notice.

The notices stand in warehouse/published/versions.yaml."""

from datetime import date
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "published" / "versions.yaml"  # main() reads it
DAYS = 90


def end(notice: date) -> date:
    """The last day: the notice and DAYS."""


def check_pull_request(root: Path, today: date | None = None) -> list[str]:
    """What is wrong with the change in the folder root against the base branch: a field or a file that a schema had and
    has no more, and a version that leaves versions.yaml too early. An empty list when nothing is."""


def main() -> int:
    """The step publish.versions: tells the last day in the files of a version with a notice."""
