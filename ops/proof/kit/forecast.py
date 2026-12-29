"""Scenario check of KITS-011: a simple forecast.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/kit/forecast.py. How it is
made is free; what counts is that it is made without the values it is compared with, and beats the last value where
a trend and a season are plain to see.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ops.proof import kit_files
from ops.proof.cases import Cases

PROVES = ["warehouse/kit/forecast.py"]
SEASON = [4, 2, -1, -3, -2, 0, 1, 3, 2, -1, -4, -1]


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kit.forecast")


def made_up(periods: int = 120) -> pd.Series:
    """A rise, a season and unrest from a fixed seed."""
    unrest = np.random.default_rng(3).normal(scale=0.5, size=periods)
    return kit_files.months(0.4 * np.arange(periods) + np.resize(SEASON, periods) + unrest)


def honest() -> str:
    """The forecast of the last 12 months does not change with these months, and both errors are right."""
    values = made_up()
    made, error, guess = program().test(values)
    other = values.copy()
    other.iloc[-12:] = 1000
    if not made.equals(program().test(other)[0]):
        return "it knew the months it had to forecast"
    if list(made.index) != list(values.index[-12:]):
        return f"months {made.index[0]} to {made.index[-1]}"
    true = values.iloc[-12:]
    right = [float((made["value"] - true).abs().mean()), float((true - values.iloc[-13]).abs().mean())]
    if not np.allclose([error, guess], right):
        return f"errors {error} and {guess}, right are {right}"
    return "better than the last value" if error < guess / 2 else f"{error} and {guess}"


def spread() -> str:
    """The range lies around the forecast, does not get narrower, and holds about 80 of 100 values."""
    made = program().forecast(made_up(), 12)
    if not ((made["low"] < made["value"]) & (made["value"] < made["high"])).all():
        return "the forecast is not within its range"
    width = made["high"] - made["low"]
    if width.iloc[-1] < width.iloc[0] * 0.999:
        return "the range gets narrower"
    unrest = np.random.default_rng(4)
    held = []
    for _ in range(20):
        values = kit_files.months(0.4 * np.arange(120) + np.resize(SEASON, 120) + unrest.normal(scale=0.5, size=120))
        one = program().test(values)[0]
        held += list((one["low"] <= values.iloc[-12:]) & (values.iloc[-12:] <= one["high"]))
    share = sum(held) / len(held)
    return "about 80 of 100" if 0.65 <= share <= 0.95 else f"{share:.0%} within the range"


def drawn() -> str:
    """The program with a kit file: what it says and what it draws."""
    with kit_files.folder():
        kit_files.save("kit.zip", kit_files.table({"wages": made_up()}))
        text = kit_files.printed(program().main, "kit.zip", "wages")
        svg = Path("forecast.svg").read_text(encoding="utf-8")
    if not text.startswith("error ") or ", simplest guess " not in text:
        return text
    return "line and range" if kit_files.lines(svg) >= 2 and kit_files.bands(svg) == 1 else "a line without its range"


def main() -> int:
    """All scenarios of KITS-011."""
    cases = Cases()
    one, two, three = (f"S-KITS-011-{number}" for number in range(1, 4))

    def says(error: float, guess: float) -> Any:
        return lambda: program().sentence(error, guess)

    cases.same(one, "120 months", found=honest, expected="better than the last value")
    cases.same(one, "both errors", found=says(1.2, 1.9), expected="error 1.2, simplest guess 1.9")
    worse = "error 2.4, simplest guess 1.9. Worse than the last value. Do not use."
    cases.same(two, "2.4 and 1.9", found=says(2.4, 1.9), expected=worse)
    warned = lambda: says(2.4, 1.9)().split(". ", 1)[1]  # noqa: E731
    cases.same(two, "the warning", found=warned, expected="Worse than the last value. Do not use.")
    cases.same(two, "equal is not worse", found=says(1.9, 1.9), expected="error 1.9, simplest guess 1.9")
    short = lambda: kit_files.refused(program().test, made_up(59))  # noqa: E731
    cases.same(one, "47 months before the last 12", found=short, expected="refused: 48 needed")
    cases.same(three, "the range", found=spread, expected="about 80 of 100")
    cases.same(three, "forecast", found=drawn, expected="line and range")
    cases.same(three, "forecast.md", found=lambda: kit_files.page("forecast"), expected="5 parts")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
