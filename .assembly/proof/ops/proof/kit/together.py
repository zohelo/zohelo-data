"""Scenario check of KITS-010: do two series move together.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/kit/together.py. The numbers are
drawn with a fixed seed, so every run has the same ones.
"""

from __future__ import annotations

import importlib
from typing import Any

import numpy as np
import pandas as pd

from ops.proof import kit_files
from ops.proof.cases import Cases

PROVES = ["warehouse/kit/together.py"]
NO_PROOF = "This is no proof of a cause."
SEASON = [4, 2, -1, -3, -2, 0, 1, 3, 2, -1, -4, -1]


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kit.together")


def trends(periods: int = 120) -> tuple[pd.Series, pd.Series]:
    """Two series that rise and have the same season, with unrest of their own."""
    draw = np.random.default_rng(1).normal(size=(2, periods))
    time, season = np.arange(periods), np.resize(SEASON, periods)
    return kit_files.months(2 * time + season + draw[0]), kit_files.months(3 * time + 2 * season + draw[1])


def follows(delay: int, sign: int = 1, often: str = "MS") -> tuple[pd.Series, pd.Series]:
    """The second series does what the first did `delay` periods before."""
    draw = np.random.default_rng(2)
    steps = np.cumsum(draw.normal(size=140))
    first, second = steps[10:130], sign * steps[10 - delay : 130 - delay] + draw.normal(scale=0.2, size=120)
    return kit_files.months(first, often=often), kit_files.months(second, often=often)


def told(first: pd.Series, second: pd.Series) -> str:
    """The sentence without its number and without the last sentence; the number must fit the words."""
    text = program().sentence(first, second)
    if not text.endswith(f". {NO_PROOF}"):
        return f"without the last sentence: {text}"
    words, _, number = text.removesuffix(f". {NO_PROOF}").partition(": ")
    if number and not 0.5 < abs(float(number)) <= 1:
        return f"{words}: {number} is not strong"
    return words + (", against each other" if number.startswith("-") else "")


def levels() -> str:
    """The two trends are almost equal in their levels, and still there is no link."""
    first, second = trends()
    if first.corr(second) < 0.99:
        return "the proof is wrong"
    return "no link" if program().link(first, second) is None else "a link"


def command() -> str:
    """The program with a kit file."""
    first, second = trends()
    with kit_files.folder():
        kit_files.save("kit.zip", kit_files.table({"a": first, "b": second}))
        return kit_files.printed(program().main, "kit.zip", "a", "b")


def main() -> int:
    """All scenarios of KITS-010."""
    cases = Cases()
    one, two, three = (f"S-KITS-010-{number}" for number in range(1, 4))
    cases.same(one, "two trends", found=lambda: told(*trends()), expected="no link between the changes")
    cases.same(one, "the levels are alike", found=levels, expected="no link")
    cases.same(two, "delay 3", found=lambda: told(*follows(3)), expected="strongest 3 months later")
    cases.same(two, "the other way", found=lambda: told(*follows(-1)), expected="strongest 1 month earlier")
    cases.same(two, "no delay", found=lambda: told(*follows(0)), expected="strongest in the same month")
    against = "strongest 2 quarters later, against each other"
    cases.same(two, "quarters", found=lambda: told(*follows(2, -1, "QS")), expected=against)
    short = lambda: kit_files.refused(program().sentence, *trends(30))  # noqa: E731
    cases.same(two, "30 months", found=short, expected="refused: 36 needed")
    every = [trends(), follows(3), follows(-1), follows(0)]
    present = lambda: {NO_PROOF in program().sentence(*pair) for pair in every}  # noqa: E731
    cases.same(three, "all, sentence present", found=present, expected={True})
    cases.same(three, "from a kit file", found=command, expected=f"no link between the changes. {NO_PROOF}")
    cases.same(three, "together.md", found=lambda: kit_files.page("together"), expected="5 parts")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
