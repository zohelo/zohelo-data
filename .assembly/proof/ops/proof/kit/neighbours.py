"""Scenario check of KITS-007: neighbours with length of the border, and what all programs of the kit share.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/kit/. Kit files are
made and read here too (write, load, codebook, series, picture), because warehouse/kit/__init__.py stands here.
"""

from __future__ import annotations

import csv
import importlib
import io
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as parquet

from ops.proof import kit_files
from ops.proof.bucket import bucket
from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.tables import tables

PROVES = ["warehouse/kit/neighbours.py", "warehouse/kit/__init__.py", "warehouse/kit/steps.yaml"]


def pair(level: str, one: str, two: str, length: float) -> list[dict[str, Any]]:
    """Two neighbours as gold.geo_neighbour holds them."""
    touch = {"level_name": level, "shared_border_km": length, "contiguity": "rook" if length else "queen"}
    return [touch | {"geography_key": a, "neighbour_key": b} for a, b in ((one, two), (two, one))]


PAIRS = [*pair("powiat", "TERC:1401", "TERC:1402", 12.404), *pair("gmina", "TERC:0201011", "TERC:0201022", 0.0)]
AREAS = {
    "kraj": ["PL"],
    "powiat": ["TERC:1401", "TERC:1402"],
    "gmina": ["TERC:0201011", "TERC:0201022", "TERC:3263011"],
}
UNITS = [{"level_name": level, "geography_key": key} for level, keys in AREAS.items() for key in keys]


def rows(first: str) -> str:
    """The rows of an area and of its neighbours, in words."""
    found = importlib.import_module("warehouse.kit.neighbours").rows(PAIRS, UNITS)
    if [list(row) for row in found] != [["area", "neighbour", "level", "border_km", "touch"]] * 5:
        return f"5 rows with 5 columns expected: {found}"
    mine = [row for row in found if first in (row["area"], row["neighbour"])]
    return "; ".join(f"{r['area']} {r['neighbour'] or '-'} {r['border_km']:g} {r['touch']}" for r in mine)


def made() -> str:
    """The step: what stands in the file, read as a program reads it."""
    program = importlib.import_module("warehouse.kit.neighbours")
    with tables({"gold.geo_neighbour": PAIRS, "gold.geo_unit": UNITS}), bucket() as files:
        if program.main():
            return "the step failed"
        body = files.body("lake", "06_published/kit/neighbours.csv").decode("utf-8")
        told = files.body("lake", "06_published/kit/neighbours.md").decode("utf-8")
    found = [(row["area"], row["neighbour"], row["border_km"]) for row in csv.DictReader(io.StringIO(body))]
    order = [("TERC:0201011", "TERC:0201022", 0.0), ("TERC:0201022", "TERC:0201011", 0.0), ("TERC:3263011", "", 0.0)]
    order += [("TERC:1401", "TERC:1402", 12.4), ("TERC:1402", "TERC:1401", 12.4)]
    same = [(area, neighbour, float(km)) for area, neighbour, km in found] == order
    if not same:
        return f"not as expected: {found}"
    return f"{len(found)} rows, {'told' if 'corner' in told else 'not told'}"


def explained() -> str:
    """The page names both ways, with an example each."""
    ways = [kit_files.section("neighbours", part) for part in ("By a shared line", "By a line or a corner")]
    return f"{len(ways)} ways explained" if all("For example" in way for way in ways) else "a way without an example"


def read_back() -> str:
    """A kit file of the portal, read by the programs of the kit."""
    kit = importlib.import_module("warehouse.kit")
    values = kit_files.months([5.1, 5.2, 5.3], "2026-01-01")
    with kit_files.folder():
        kit_files.save("kit.zip", kit_files.table({"rate": values, "wages": values.where(values != 5.2)}))
        frame, book = kit.load("kit.zip"), kit.codebook("kit.zip")
        parquet.write_table(pa.Table.from_pandas(frame, preserve_index=False), "kit.parquet")
        again = kit.load("kit.parquet")
    pd.testing.assert_frame_equal(again, frame, check_dtype=False)
    first, wages = kit.series(frame, "rate"), kit.series(frame, "wages", "PL")
    words = [f"{first.index[0]:%Y-%m-%d} {first.iloc[0]}", f"{len(wages)} wages", f"{len(book)} columns told"]
    return ", ".join(words)


def periods() -> list[str]:
    """The first days of the periods of a CSV."""
    kit = importlib.import_module("warehouse.kit")
    with kit_files.folder() as here:
        (here / "a.csv").write_text("area,period,x\nPL,2024,1\nPL,2024-Q3,1\nPL,2024-11,1\n", encoding="utf-8")
        return [f"{day:%Y-%m-%d}" for day in kit.load("a.csv")["period"]]


def refusals() -> list[str]:
    """What series() refuses."""
    kit = importlib.import_module("warehouse.kit")
    frame = pd.concat([pd.DataFrame({"area": [a], "period": [pd.Timestamp(2024, 1, 1)], "x": [1.0]}) for a in "AB"])
    return [kit_files.refused(kit.series, frame, "y"), kit_files.refused(kit.series, frame, "x")]


def drawn() -> str:
    """A picture with two lines and a band."""
    kit = importlib.import_module("warehouse.kit")
    values = kit_files.months([1, 3, 2])
    svg = kit.picture({"rate": values, "trend": values + 1}, (values - 1, values + 1))
    named = all(f">{word}<" in svg for word in ("rate", "trend"))
    return f"{kit_files.lines(svg)} lines, {kit_files.bands(svg)} band{'' if named else ', without names'}"


def main() -> int:
    """All scenarios of KITS-007."""
    cases = Cases()
    one, two, three, four = (f"S-KITS-007-{number}" for number in range(1, 5))
    both = "TERC:1401 TERC:1402 12.4 line; TERC:1402 TERC:1401 12.4 line"
    cases.same(one, "12.4 km, 2 rows, 12.4", found=lambda: rows("TERC:1401"), expected=both)
    corner = "TERC:0201011 TERC:0201022 0 corner; TERC:0201022 TERC:0201011 0 corner"
    cases.same(two, "0, corner", found=lambda: rows("TERC:0201011"), expected=corner)
    cases.same(three, "island, listed", found=lambda: rows("TERC:3263011"), expected="TERC:3263011 - 0 none")
    cases.same(one, "the file", found=made, expected="5 rows, told")
    line = "warehouse.kit.neighbours:main, monthly"
    cases.same(one, "the step", found=lambda: step("warehouse/kit/steps.yaml", "kit.neighbours"), expected=line)
    cases.same(four, "2 ways, explained", found=explained, expected="2 ways explained")
    said = "2026-01-01 5.1, 2 wages, 4 columns told"
    cases.same(one, "a kit file is read", found=read_back, expected=said)
    cases.same(one, "periods", found=periods, expected=["2024-01-01", "2024-07-01", "2024-11-01"])
    no = ["refused: y is not in the file", "refused: 2 areas, name one"]
    cases.same(one, "what is refused", found=refusals, expected=no)
    cases.same(one, "a picture", found=drawn, expected="2 lines, 1 band")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
