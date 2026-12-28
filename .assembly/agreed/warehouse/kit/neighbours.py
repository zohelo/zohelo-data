"""The file of neighbours: 06_published/kit/neighbours.csv (KITS-007)."""

from typing import Any

import pyarrow as pa

COLUMNS = ("area", "neighbour", "level", "border_km", "touch")


def rows(neighbours: list[dict[str, Any]], units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """neighbours: rows of gold.bridge_geography_neighbour; units: rows of gold.dim_geography ("level_name",
    "geography_key") of the levels wojewodztwo, powiat and gmina. One row per pair and direction with border_km (one
    decimal; 0 for a corner) and touch "line" or "corner". An area without a neighbour has one row with "" as
    neighbour, 0 and "none". By level, area, neighbour."""


def table(found: list[dict[str, Any]]) -> pa.Table:
    """The rows with COLUMNS; border_km is a double, the others are texts."""


def main() -> int:
    """The step kit.neighbours, monthly. Answers 0."""
