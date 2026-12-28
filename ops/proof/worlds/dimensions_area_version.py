"""What the checks of DIM-002 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from datetime import date
from itertools import pairwise
from typing import Any

import pyarrow as pa

from ops.proof.geography import put_borders, put_parents, square
from ops.proof.product import Product, key, reasons, tables
from ops.proof.store import Store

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

    def first(self, versions: bool = True) -> None:
        """The first build; without `versions` only the list of areas."""
        put_parents(self.store)
        borders = [
            ("gmina", "0201022", "Bolesławiec", 28700.0, square(15, 51)),
            ("kraj", "0", "Polska", 1.0, square(16, 51)),
        ]
        put_borders(self.store, borders)
        tables(self.store, "poc_dim_geography", *(["dim_geography_version"] if versions else []))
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
