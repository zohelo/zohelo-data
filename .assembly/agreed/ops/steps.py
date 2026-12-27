"""The steps of all parts, found by name (OPER-003).

Every steps.yaml of a part, and warehouse/warehouse.yaml under "steps", holds
    <step>: <module>:<function>
or, with more to say,
    <step>: {run: "<module>:<function>", after: <step>, when: <time>, at: <place of the build>}
The function takes no input and answers None or the number with which the program ends.
"""

from pathlib import Path
from typing import NamedTuple


class Step(NamedTuple):
    name: str
    run: str  # "<module>:<function>"
    file: str  # the file that names it, as a path from the repository
    after: str = ""
    when: str = ""
    at: str = ""


def steps(root: Path | None = None) -> dict[str, Step]:
    """Every step by name; files in the order of their paths, steps in the order of the file."""


def faults(root: Path | None = None) -> list[str]:
    """What the configuration check refuses, for example "gold.publish: warehouse.publish has no function mian" and
    "gold.publish twice: warehouse/warehouse.yaml and warehouse/x/steps.yaml"."""


def start(name: str, root: Path | None = None) -> int:
    """Runs the step and, when it ended well, every step with "after: <name>". Answers the first number not 0."""
