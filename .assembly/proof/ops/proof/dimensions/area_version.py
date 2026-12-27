"""Scenario check of DIM-002: an area whose status or name changes gets a new version with the date of the register.

Written by the architect before the code.

gold.dim_geography (poc_dim_geography.sql) keeps its rows and columns and gets the last column

    valid_from  date  the official start of the area of today: valid_from of silver.prg_units (its codes are the TERYT
                      codes; unit_level kraj, wojewodztwo, powiat, gmina) for Poland and its units, 2027-01-01 for a
                      region with nuts_relation from_2027, else empty

gold.dim_geography_version (warehouse/models/gold/dimensions/dim_geography_version.sql) has one row per area and
version, made from gold.dim_geography and from its own rows of before:

    geography_version_sk   poc_sk('geography_version', [geography_version_key])
    geography_version_key  <area_key>|<valid_from as 2026-01-01>
    area_key               stays the same when the status changes: 'TERC:' and the first six digits for a commune with
                           the type 1, 2 or 3, else the geography_key
    geography_key, name, level_name, teryt_unit_type   as gold.dim_geography has them in this version
    valid_from             first day
    valid_to               last day; empty for the open version
    start_basis            'official' or 'not official'
    is_current             true for the open version
    is_special, is_inferred   the special members _T, _Z, _X and _U have one row each: the key is their name, the dates
                           and start_basis are empty, is_current is true

The rules of a build, for each area that is not a special member:
- An area seen for the first time starts at valid_from of gold.dim_geography with 'official', and where that is empty
  at 1995-01-01, the first period we have, with 'not official'.
- When geography_key, name, level_name or teryt_unit_type differ from the open version, the open version ends the day
  before the new one starts. The new one is 'official' and starts at valid_from of gold.dim_geography when that is later
  than the start of the open version, else at teryt_state_date when that is later; when neither is, the open
  version takes the new values and keeps its dates.
- An area with a TERYT code (area_key begins with TERC:) that gold.dim_geography no longer has ends the day before the
  newest teryt_state_date. Every other version stays exactly as it is, so a second build changes nothing.

The materialization "table" empties the table before it writes the new rows. The rows of before have to be copied into
a table in memory first (a pre_hook), or the versions are lost.

The macro before_replace__area_version(relation, copy) in warehouse/macros/rules/dimensions/area_version.sql answers
only for gold.dim_geography_version: a row with the column reason, '<area_key> overlaps', per area that has two versions
with a common day, in the order of area_key (an open version has no end). OPER-030 asks it before every exchange.

The description file has table_type conformed_dimension and rows_at_most.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise
from typing import Any

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.geography import put_borders, put_parents, square
from ops.proof.product import Product, described, key, reasons, tables
from ops.proof.store import Store

PROVES = [
    "warehouse/models/gold/poc_dim_geography.sql",
    "warehouse/models/gold/dimensions/dim_geography_version.sql",
    "warehouse/models/gold/dimensions/_dim_geography_version.yml",
    "warehouse/macros/rules/dimensions/area_version.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "gold.dim_geography_version"
COLUMNS = [
    "geography_version_sk", "geography_version_key", "area_key", "geography_key", "name", "level_name",
    "teryt_unit_type", "valid_from", "valid_to", "start_basis", "is_current", "is_special", "is_inferred",
]  # fmt: skip
WORDS = {"gmina wiejska": "village commune", "gmina miejska": "town"}
BEFORE, CHANGE, LATER = date(2012, 9, 26), date(2026, 1, 1), date(2026, 7, 1)
AREA = "TERC:020102"


class Versions:
    """The table after each of the builds."""

    def __init__(self, store: Store, product: Product) -> None:
        self.store, self.product = store, product
        self.areas: list[dict[str, Any]] = []

    def first(self) -> None:
        put_parents(self.store)
        borders = [
            ("gmina", "0201022", "Bolesławiec", 28700.0, square(15, 51)),
            ("kraj", "0", "Polska", 1.0, square(16, 51)),
        ]
        put_borders(self.store, borders)
        tables(self.store, "poc_dim_geography", "dim_geography_version")
        self.areas = self.store.rows("gold.dim_geography")

    def build(self, without: str = "", **changes: Any) -> None:
        """A build after gold.dim_geography has changed for the commune 0201022."""
        rows = [
            {**row, **changes} if row["geography_key"] == "TERC:0201022" else row
            for row in self.areas
            if row["geography_key"] != without
        ]
        found = pa.Table.from_pylist(rows).schema  # a column without any value counts as text
        fields = [pa.field(field.name, pa.string()) if pa.types.is_null(field.type) else field for field in found]
        self.store.put("gold.dim_geography", rows, pa.schema(fields))
        tables(self.store, "dim_geography_version")

    def of(self, area: str) -> list[dict[str, Any]]:
        rows = [row for row in self.store.rows(TABLE) if row["area_key"] == area]
        return sorted(rows, key=lambda row: str(row["valid_from"]))

    def shape(self, area: str) -> str:
        """Number of rows, and whether each version starts the day after the one before."""
        rows = self.of(area)
        steps = [(after["valid_from"] - (before["valid_to"] or date.max)).days for before, after in pairwise(rows)]
        gap = "a gap" if any(step > 1 for step in steps) else "no gap"
        return f"{len(rows)} rows, {gap}, {'an overlap' if any(step < 1 for step in steps) else 'no overlap'}"

    def dates(self, area: str) -> list[tuple[Any, ...]]:
        names = ("geography_key", "teryt_unit_type", "valid_from", "valid_to", "start_basis", "is_current")
        return [tuple(row[name] for name in names) for row in self.of(area)]

    def at(self, day: date) -> str:
        """The status of the commune on a day."""
        rows = [row for row in self.of(AREA) if row["valid_from"] <= day <= (row["valid_to"] or date.max)]
        return " and ".join(WORDS[row["teryt_unit_type"]] for row in rows)

    def keys(self) -> str:
        rows = self.store.rows(TABLE)
        wrong = 0
        for row in rows:
            name = row["area_key"] if row["is_special"] else f"{row['area_key']}|{row['valid_from']}"
            wrong += (row["geography_version_key"], row["geography_version_sk"]) != (
                name,
                key("geography_version", name),
            )
        order = "columns as agreed" if list(rows[0]) == COLUMNS else f"columns {', '.join(rows[0])}"
        special = sorted(row["geography_key"] for row in rows if row["is_special"])
        return f"{wrong} wrong keys, {order}, special {' '.join(special)}"

    def refused(self, rows: list[tuple[str, date, date | None]], table: str = TABLE) -> str:
        copy = [{"area_key": area, "valid_from": start, "valid_to": end} for area, start, end in rows]
        found = reasons(self.store, self.product, "area_version", table, copy)
        return f"stopped: {found}" if found else "not stopped"


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        table = Versions(store, product)

        def start(area: str) -> str:
            row = table.of(area)[0]
            return f'{row["valid_from"]}, "{row["start_basis"]}"'

        def dated() -> dict[str, date | None]:
            names = ("TERC:0201022", "PL", "TERC:1465011")
            return {row["geography_key"]: row["valid_from"] for row in table.areas if row["geography_key"] in names}

        cases.same(
            "S-DIM-002-3", "no date", found=lambda: table.first() or start("DE"), expected='1995-01-01, "not official"'
        )
        cases.same(
            "S-DIM-002-3", "a date in the register", found=lambda: start(AREA), expected='2012-09-26, "official"'
        )
        cases.same(
            "S-DIM-002-3",
            "the starts in the list of areas",
            found=dated,
            expected={"TERC:0201022": BEFORE, "PL": BEFORE, "TERC:1465011": None},
        )
        cases.same(
            "S-DIM-002-3",
            "keys and columns",
            found=table.keys,
            expected="0 wrong keys, columns as agreed, special _T _U _X _Z",
        )
        cases.same(
            "S-DIM-002-3",
            "the description file",
            found=lambda: described(product, "dim_geography_version", "conformed_dimension", COLUMNS, COLUMNS[:2], 212),
            expected="complete",
        )
        town = {"geography_key": "TERC:0201021", "teryt_unit_type": "gmina miejska", "valid_from": CHANGE}
        village = ("TERC:0201022", "gmina wiejska", BEFORE, CHANGE - timedelta(days=1), "official", False)
        both = [village, ("TERC:0201021", "gmina miejska", CHANGE, None, "official", True)]
        cases.same(
            "S-DIM-002-1",
            "village commune until 2025-12-31, town from 2026-01-01",
            found=lambda: table.build(**town) or table.shape(AREA),
            expected="2 rows, no gap, no overlap",
        )
        cases.same("S-DIM-002-1", "the two versions", found=lambda: table.dates(AREA), expected=both)
        cases.same("S-DIM-002-2", "2025", found=lambda: table.at(date(2025, 7, 1)), expected="village commune")
        cases.same(
            "S-DIM-002-2", "the last day", found=lambda: table.at(date(2025, 12, 31)), expected="village commune"
        )
        cases.same("S-DIM-002-2", "2026", found=lambda: table.at(CHANGE), expected="town")
        renamed = {**town, "name": "Bolesławiec Nowy", "teryt_state_date": LATER}
        cases.same(
            "S-DIM-002-1",
            "a new name with the date of the list only, and a county that is gone",
            found=lambda: (
                table.build(without="TERC:2402", **renamed) or (table.dates(AREA)[1:], table.dates("TERC:2402"))
            ),
            expected=(
                [
                    ("TERC:0201021", "gmina miejska", CHANGE, LATER - timedelta(days=1), "official", False),
                    ("TERC:0201021", "gmina miejska", LATER, None, "official", True),
                ],
                [("TERC:2402", "powiat", date(1995, 1, 1), LATER - timedelta(days=1), "not official", False)],
            ),
        )
        before = store.rows(TABLE) if store.exists(TABLE) else []
        cases.same(
            "S-DIM-002-1",
            "the same build again",
            found=lambda: table.build(without="TERC:2402", **renamed) or (len(before) > 0, store.rows(TABLE) == before),
            expected=(True, True),
        )
        old, new = (date(2020, 1, 1), date(2026, 1, 30)), (CHANGE, None)
        cases.same(
            "S-DIM-002-4",
            "overlap of 30 days",
            found=lambda: table.refused([("TERC:0201", *old), ("TERC:0201", *new), ("TERC:14", *old)]),
            expected="stopped: TERC:0201 overlaps",
        )
        cases.same(
            "S-DIM-002-4",
            "one common day, two open versions and a version after another",
            found=lambda: table.refused(
                [
                    ("B", *old),
                    ("B", old[1], None),
                    ("A", *new),
                    ("A", LATER, None),
                    ("C", *old),
                    ("C", date(2026, 1, 31), None),
                ]
            ),
            expected="stopped: A overlaps; B overlaps",
        )
        cases.same(
            "S-DIM-002-4",
            "another table is not asked",
            found=lambda: table.refused([("TERC:0201", *old), ("TERC:0201", *new)], "gold.dim_other"),
            expected="not stopped",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
