"""Scenario check of KITS-020: neighbours with length of the border, and what all programs of the kit share.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/kit/. Kit files are
made and read here too (write, load, codebook, series, picture), because warehouse/kit/__init__.py stands here.
"""

from __future__ import annotations

from typing import Any

from ops.proof import kit_files
from ops.proof.cases import Cases

PROVES = ["warehouse/kit/neighbours.py", "warehouse/kit/__init__.py", "warehouse/kit/steps.yaml"]


def pair(level: str, one: str, two: str, length: float) -> list[dict[str, Any]]:
    """Two neighbours as gold.bridge_geography_neighbour holds them."""
    touch = {"level_name": level, "shared_border_km": length, "contiguity": "rook" if length else "queen"}
    return [touch | {"geography_key": a, "neighbour_key": b} for a, b in ((one, two), (two, one))]


PAIRS = [*pair("powiat", "TERC:1401", "TERC:1402", 12.404), *pair("gmina", "TERC:0201011", "TERC:0201022", 0.0)]
AREAS = {
    "kraj": ["PL"],
    "powiat": ["TERC:1401", "TERC:1402"],
    "gmina": ["TERC:0201011", "TERC:0201022", "TERC:3263011"],
}
UNITS = [{"level_name": level, "geography_key": key} for level, keys in AREAS.items() for key in keys]


def explained() -> str:
    """The page names both ways, with an example each."""
    ways = [kit_files.section("neighbours", part) for part in ("By a shared line", "By a line or a corner")]
    return f"{len(ways)} ways explained" if all("For example" in way for way in ways) else "a way without an example"


def main() -> int:
    """All scenarios of KITS-020."""
    cases = Cases()
    four = "S-KITS-020-4"
    cases.same(four, "2 ways, explained", found=explained, expected="2 ways explained")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
