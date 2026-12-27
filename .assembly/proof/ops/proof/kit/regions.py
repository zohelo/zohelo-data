"""Scenario check of KITS-012: do regions grow closer.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/kit/regions.py. The made-up
regions lie on a square of 5 by 5, so that everybody can see who is a neighbour of whom.
"""

from __future__ import annotations

import importlib
import math
import re
from typing import Any

import numpy as np
import pandas as pd

from ops.proof import kit_files
from ops.proof.cases import Cases

PROVES = ["warehouse/kit/regions.py"]
PLACES = [(row, column) for row in range(5) for column in range(5)]
NAMES = {place: f"NUTS:XX{chr(65 + place[0])}{place[1]}" for place in PLACES}
PAIRS = [(NAMES[a], NAMES[b]) for a in PLACES for b in PLACES if abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1]


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.kit.regions")


def made_up(half: float, years: int = 20, unrest: float = 0.0) -> pd.DataFrame:
    """Regions whose distance from the common path is halved in `half` years; a negative number doubles it."""
    draw = np.random.default_rng(5)
    gaps = dict(zip(NAMES.values(), np.linspace(-1, 1, 25), strict=True))
    rows = []
    for area, gap in gaps.items():
        for year in range(years + 1):
            level = 10 + 0.02 * year + gap * math.exp(-math.log(2) / half * year) + draw.normal(scale=unrest)
            more = {"wages": level * 100 + draw.normal(), "rain": draw.normal(), "flat": 1.0}
            rows.append({"area": area, "period": pd.Timestamp(2000 + year, 1, 1), "gdp": math.exp(level), **more})
    return pd.DataFrame(rows).sample(frac=1, random_state=1)


def noise() -> pd.DataFrame:
    """Regions whose growth has nothing to do with where they began."""
    draw = np.random.default_rng(6)
    first, growth = draw.normal(10, 0.5, 25), draw.normal(0.3, 0.05, 25)
    ends = [(2000, first), (2020, first + growth)]
    rows = [
        {"area": area, "period": pd.Timestamp(year, 1, 1), "gdp": math.exp(value)}
        for year, values in ends
        for area, value in zip(NAMES.values(), values, strict=True)
    ]
    return pd.DataFrame(rows)


def closer(frame: pd.DataFrame) -> Any:
    """What it says about the regions."""
    return lambda: program().closer(frame, "gdp")


def alike(kind: str) -> str:
    """How alike neighbours are, with the range of chance."""
    values = {"slope": lambda p: p[0] + p[1], "board": lambda p: (p[0] + p[1]) % 2}
    chance = np.random.default_rng(7).normal(size=25)
    given = {NAMES[p]: float(values[kind](p) if kind in values else chance[n]) for n, p in enumerate(PLACES)}
    measure, low, high = program().likeness(given, PAIRS)
    if program().likeness(given, PAIRS) != (measure, low, high):
        return "another range in every run"
    mean = float(np.mean(list(given.values())))
    top = sum((given[a] - mean) * (given[b] - mean) for a, b in PAIRS) / len(PAIRS)
    right = top / float(np.mean([(value - mean) ** 2 for value in given.values()]))
    if not math.isclose(measure, right, abs_tol=1e-9) or not low < 0 < high:
        return f"{measure} with {low} to {high}, right is {right}"
    return "above 0 with its range" if measure > high else "below its range" if measure < low else "within its range"


def mixed(*codes: str) -> str:
    """Regions of more than one version."""
    frame = made_up(35)
    frame["area"] = frame["area"].replace(dict(zip(sorted(NAMES.values()), (f"NUTS:{code}" for code in codes))))  # noqa: B905
    return kit_files.refused(program().closer, frame, "gdp")


def goes_with() -> list[str]:
    """Which measure goes with the difference."""
    found = program().goes_with(made_up(35), "gdp")
    return [name for name, strength in found.items() if abs(strength) > 0.8]


def command() -> str:
    """The program with a kit file and the file of neighbours."""
    frame = made_up(35)
    frame["period"] = frame["period"].dt.year.astype(str)
    lines = ["area,neighbour,level,border_km,touch", *(f"{a},{b},x,1.0,line" for a, b in PAIRS), "NUTS:XXZ9,,x,0,none"]
    with kit_files.folder() as here:
        kit_files.save("kit.zip", frame)
        (here / "neighbours.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        text = kit_files.printed(program().main, "kit.zip", "gdp", "neighbours.csv")
    wanted = ["closer, half of the gap in 35 years", "wages", "eighbours"]
    lost = [word for word in wanted if word not in text]
    return f"without {lost}: {text}" if lost else "closer, wages, neighbours"


def page() -> str:
    """The page of the theme."""
    parts = kit_files.page("regions", (*kit_files.PARTS, "Measures"))
    papers = set(re.findall(r"https://doi\.org/[^\s)>\]]+", kit_files.section("regions", "Papers")))
    listed = (kit_files.ROOT / "docs" / "research-kit" / "reading.md").read_text(encoding="utf-8")
    missing = [paper for paper in papers if paper not in listed]
    if parts != "6 parts" or missing:
        return f"{parts}, not on the reading list: {missing}"
    return f"question, measures, limits, {len(papers)} papers"


def main() -> int:
    """All scenarios of KITS-012."""
    cases = Cases()
    one, two, three, four = (f"S-KITS-012-{number}" for number in range(1, 5))
    half = "closer, half of the gap in 35 years"
    cases.same(one, "made-up regions", found=closer(made_up(35)), expected=half)
    ten = closer(made_up(10, unrest=0.001))
    cases.same(one, "faster, with unrest", found=ten, expected="closer, half of the gap in 10 years")
    cases.same(one, "the other way", found=closer(made_up(-30)), expected="further apart")
    cases.same(one, "neither", found=closer(noise()), expected="neither closer nor further apart")
    cases.same(one, "what goes with it", found=goes_with, expected=["wages"])
    cases.same(one, "from a kit file", found=command, expected="closer, wages, neighbours")
    slope = lambda: f"measure of likeness {alike('slope')}"  # noqa: E731
    cases.same(two, "alike neighbours", found=slope, expected="measure of likeness above 0 with its range")
    cases.same(two, "a chess board", found=lambda: alike("board"), expected="below its range")
    cases.same(two, "chance", found=lambda: alike("chance"), expected="within its range")
    cases.same(three, "mixed", found=lambda: mixed("NL31", "NL35"), expected="refused: 2 versions")
    whole = f"not refused: {half}"
    cases.same(three, "only one version", found=lambda: mixed("NL35", "PT19", "PL21"), expected=whole)
    few = made_up(35)[lambda frame: frame["area"].str.startswith("NUTS:XXA")]
    no = lambda: kit_files.refused(program().closer, few, "gdp")  # noqa: E731
    cases.same(three, "5 regions", found=no, expected="refused: 10 regions needed")
    cases.same(four, "regions.md", found=page, expected="question, measures, limits, 3 papers")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
