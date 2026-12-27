"""Scenario check of KITS-009: the trend without the season.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/kit/trend.py; the numbers come
from ops/proof/kit_files.py.
"""

from __future__ import annotations

import importlib
from typing import Any

import pandas as pd

from ops.proof import kit_files
from ops.proof.cases import Cases

PROVES = ["warehouse/kit/trend.py"]
SEASON = [4, 2, -1, -3, -2, 0, 1, 3, 2, -1, -4, -1]  # adds up to 0
UNEVEN = [0.3, -0.4, 0.1, 0.5, -0.5, -0.2, 0.2]  # no month of the year is favoured in the long run


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kit.trend")


def made_up(rise: float, periods: int = 60, often: str = "MS", uneven: float = 0) -> pd.Series:
    """A fixed rise, a fixed season and, when asked for, some unrest."""
    season = SEASON if often == "MS" else [3, -1, -4, 2]
    numbers = [100 + rise * n + season[n % len(season)] + uneven * UNEVEN[n % 7] for n in range(periods)]
    return kit_files.months(numbers, often=often)


def taken_out() -> str:
    """How far trend and season are from what the numbers were made of."""
    trend, season = program().parts(made_up(1))
    wrong = max(abs(trend.iloc[n] - 100 - n) for n in range(6, 54))
    odd = max(abs(season.iloc[n] - SEASON[n % 12]) for n in range(60))
    return "the season is out" if wrong < 0.2 and odd < 0.2 and len(trend) == 60 else f"trend {wrong}, season {odd}"


def missing() -> pd.Series:
    """A series with a hole."""
    return made_up(1).drop(pd.Timestamp(2016, 5, 1))


def command(*arguments: str) -> str:
    """The program with a kit file."""
    with kit_files.folder():
        kit_files.save("kit.zip", kit_files.table({"wages": made_up(1), "short": made_up(1).iloc[:20]}))
        return kit_files.printed(program().main, "kit.zip", *arguments)


def main() -> int:
    """All scenarios of KITS-009."""
    cases = Cases()
    one, two, three = (f"S-KITS-009-{number}" for number in range(1, 4))

    def says(values: pd.Series) -> Any:
        return lambda: program().sentence(values)

    cases.same(one, "made-up series", found=says(made_up(1)), expected="rises by 1.0 a month")
    cases.same(one, "with unrest", found=says(made_up(1, uneven=1)), expected="rises by 1.0 a month")
    cases.same(one, "it falls", found=says(made_up(-0.5, 24, "QS")), expected="falls by 0.5 a quarter")
    cases.same(one, "it stays", found=says(made_up(0, uneven=1)), expected="stays")
    cases.same(one, "the parts", found=taken_out, expected="the season is out")
    cases.same(one, "from a kit file", found=lambda: command("wages"), expected="rises by 1.0 a month")

    def no(values: pd.Series) -> Any:
        return lambda: kit_files.refused(program().sentence, values)

    cases.same(two, "20 months", found=no(made_up(1, 20)), expected="refused: 36 needed")
    cases.same(two, "36 are enough", found=says(made_up(1, 36)), expected="rises by 1.0 a month")
    cases.same(two, "8 quarters", found=no(made_up(1, 8, "QS")), expected="refused: 12 needed")
    cases.same(two, "a hole", found=no(missing()), expected="refused: 1 period is missing")
    years = kit_files.months(range(40), "1980-01-01", "YS")
    cases.same(two, "years", found=no(years), expected="refused: monthly or quarterly values only")
    cases.same(two, "from a kit file", found=lambda: command("short"), expected="refused: 36 needed")
    cases.same(three, "trend.md", found=lambda: kit_files.page("trend"), expected="5 parts")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
