"""Ready analysis: do regions grow closer (KITS-012).
python -m warehouse.kit.regions <kit file> <column> [neighbours.csv]"""

from collections.abc import Sequence

import pandas as pd


def closer(frame: pd.DataFrame, column: str) -> str:
    """Compares the first and the last period: do regions that began lower grow faster? "closer, half of the gap in 35
    years", "further apart", or "neither closer nor further apart" when the link between the logarithm of the first
    value and the yearly growth is not larger than twice its error. ValueError "2 versions" when the areas are of more
    than one version of the regions (`versions`), "10 regions needed" when fewer have both values."""


# The regions of level 2 that differ between NUTS 2021 and 2024 (from the lists of Eurostat, GISCO). The code is without
# the "NUTS:" of the key. The United Kingdom, not in 2024 any more, is no sign of a mixture.
ONLY_2021 = ("NL31", "NL33", "PT16", "PT17", "PT18")
ONLY_2024 = ("NL35", "NL36", "PT19", "PT1A", "PT1B", "PT1C", "PT1D")


def versions(areas: Sequence[str]) -> list[str]:
    """["2021", "2024"] when areas of both lists are among them, one of the two when areas of one list are, else []."""


def likeness(values: dict[str, float], pairs: Sequence[tuple[str, str]]) -> tuple[float, float, float]:
    """(measure, low, high): Moran's I of the values with neighbours of equal weight, and the range that holds 95 of 100
    measures when the same values are dealt out to the regions at random (the same draws in every run)."""


def goes_with(frame: pd.DataFrame, column: str) -> dict[str, float]:
    """The other columns with their correlation with this one over the regions in the last period, the strongest
    first."""


def main(arguments: list[str]) -> int:
    """Prints the sentences."""
