"""A lakehouse in memory for programs that read tables, so that a proof needs no temporary store.

    from ops.proof.tables import one_kpi, tables

    with tables(one_kpi()) as catalog:
        kpi.read(catalog, "gold", {"unemployment_rate"}, waits=())

It stands in for ingestion.common.r2.catalog, so a program that asks for the catalog itself must call it through its
module: r2.catalog(). It knows load_table, table_exists, list_tables and list_namespaces; a loaded table knows
scan(row_filter, selected_fields, snapshot_id), with to_arrow, to_pandas and plan_files, schema(),
current_snapshot().summary and metadata.current_snapshot_id. A missing table gives the error of the real catalog. Nothing can be written.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
import hashlib
from typing import Any
from unittest import mock

import pyarrow as pa
import pyarrow.compute as pc
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.schema import Schema


def _schema(table: pa.Table) -> Schema:
    from pyiceberg.io.pyarrow import _pyarrow_to_schema_without_ids
    from pyiceberg.schema import assign_fresh_schema_ids

    return assign_fresh_schema_ids(_pyarrow_to_schema_without_ids(table.schema))


class Scan:
    """The rows and columns a program asks for."""

    def __init__(self, table: pa.Table, row_filter: Any, selected_fields: tuple[str, ...]) -> None:
        self.table, self.row_filter, self.fields = table, row_filter, selected_fields

    def to_arrow(self) -> pa.Table:
        """The rows, filtered as Iceberg filters them."""
        from pyiceberg.expressions import AlwaysTrue, parser
        from pyiceberg.expressions.visitors import bind
        from pyiceberg.io.pyarrow import expression_to_pyarrow

        wanted = parser.parse(self.row_filter) if isinstance(self.row_filter, str) else self.row_filter
        found = self.table
        if wanted is not None and not isinstance(wanted, AlwaysTrue):
            schema = _schema(found)
            found = found.filter(expression_to_pyarrow(bind(schema, wanted, case_sensitive=True), schema))
        return found if "*" in self.fields else found.select([n for n in found.column_names if n in self.fields])

    def to_pandas(self) -> Any:
        """The same as a data frame."""
        return self.to_arrow().to_pandas()

    def plan_files(self) -> list[Any]:
        """The data files that hold these rows, one for each gold_block, as the observations are kept in Gold. The name
        of a file follows its content, so changed rows stand in another file."""
        rows = Scan(self.table, self.row_filter, ("*",)).to_arrow()
        files = []
        for block in sorted(set(rows["gold_block"].to_pylist())):
            whole = self.table.filter(pc.equal(self.table["gold_block"], block))
            content = hashlib.sha256(repr(whole.to_pydict()).encode()).hexdigest()[:12]
            name = f"s3://lake/04_gold/{block.replace(':', '/')}/made.{content}.parquet"
            size = 1000 + 10 * whole.num_rows
            files.append(
                mock.Mock(file=mock.Mock(file_path=name, file_size_in_bytes=size, record_count=whole.num_rows))
            )
        return files


class Table:
    """One table."""

    def __init__(self, rows: pa.Table) -> None:
        self.rows = rows
        self.metadata = mock.Mock(current_snapshot_id=1)

    def scan(self, row_filter: Any = None, selected_fields: tuple[str, ...] = ("*",), **_: Any) -> Scan:
        """The question a program asks."""
        return Scan(self.rows, row_filter, tuple(selected_fields))

    def schema(self) -> Schema:
        """The columns."""
        return _schema(self.rows)

    def current_snapshot(self) -> Any:
        """The newest state; its summary holds the number of rows, as text."""
        return mock.Mock(snapshot_id=1, timestamp_ms=0, summary={"total-records": str(self.rows.num_rows)})


class Catalog:
    """The tables by name, "gold.dim_series". asked holds the names of the tables that were read, in their order."""

    def __init__(self, held: dict[str, Any]) -> None:
        self.held = {
            name: rows if isinstance(rows, pa.Table) else pa.Table.from_pylist(rows) for name, rows in held.items()
        }
        self.asked: list[str] = []

    @staticmethod
    def _name(name: str | tuple[str, ...]) -> str:
        return name if isinstance(name, str) else ".".join(name)

    def load_table(self, name: str | tuple[str, ...]) -> Table:
        """The table, or the error of the real catalog."""
        if self._name(name) not in self.held:
            raise NoSuchTableError(f"Table does not exist: {self._name(name)}")
        self.asked.append(self._name(name))
        return Table(self.held[self._name(name)])

    def table_exists(self, name: str | tuple[str, ...]) -> bool:
        """Is there such a table?"""
        return self._name(name) in self.held

    def list_tables(self, namespace: str | tuple[str, ...]) -> list[tuple[str, ...]]:
        """The tables of a group."""
        return [tuple(name.split(".")) for name in sorted(self.held) if name.split(".")[0] == self._name(namespace)]

    def list_namespaces(self) -> list[tuple[str, ...]]:
        """The groups."""
        return [(group,) for group in sorted({name.split(".")[0] for name in self.held})]


@contextmanager
def tables(held: dict[str, Any]) -> Iterator[Catalog]:
    """The catalog answers from these tables, each a list of rows or an Arrow table, as long as the block runs."""
    catalog = Catalog(held)
    with mock.patch("ingestion.common.r2.catalog", side_effect=lambda *_, **__: catalog):
        yield catalog


def one_kpi(kpi: str = "unemployment_rate") -> dict[str, pa.Table]:
    """The tables warehouse/kpi.py reads, with 4 values of one KPI for Poland: 3 for all, 1 for women, and one value of
    another measure that belongs to no KPI."""
    text = pa.string()
    measure, other = "gus:RATE:pct", "gus:OTHER:pct"
    days = [date(2024, 1, 1), date(2025, 1, 1), date(2026, 1, 1)]

    def fact(series: str, day: date, value: float, key: str = measure) -> dict[str, Any]:
        row = {"series_key": series, "measure_key": key, "geography_key": "PL", "date_key": day, "frequency": "A"}
        more = {"observation_status_key": "A", "source_system": "gus", "gold_block": "curated:poc_build_gus"}
        return row | {"value": value} | more

    slots = {f"slot_{n}_code": None for n in range(1, 9)}
    breakdown = pa.schema([("breakdown_sk", pa.int64()), ("dataset_key", text), *((name, text) for name in slots)])
    return {
        "gold.bridge_kpi_measure": pa.table(
            {
                "kpi_key": [kpi],
                "measure_key": [measure],
                "definition": ["share of the labour force"],
                "ratio": pa.array([None], pa.float64()),
                "target_unit_key": pa.array([None], text),
            }
        ),
        "gold.dim_indicator": pa.table(
            {"measure_key": [measure, other], "subject_area": ["labour_market"] * 2, "frequencies": ["|A|"] * 2}
        ),
        "gold.fact_labour_market_annual": pa.Table.from_pylist(
            [
                *(fact("all", day, value) for day, value in zip(days, (5.0, 5.1, 5.2), strict=True)),
                fact("women", days[2], 4.5),
                fact("other", days[2], 99.0, other),
            ]
        ),
        "gold.dim_series": pa.table(
            {
                "series_key": ["all", "women", "other"],
                "measure_key": [measure, measure, other],
                "breakdown_sk": [1, 2, 1],
                "is_total": [True] * 3,
            }
        ),
        "gold.dim_breakdown": pa.Table.from_pylist(
            [
                {"breakdown_sk": 1, "dataset_key": "gus:RATE"} | slots,
                {"breakdown_sk": 2, "dataset_key": "gus:RATE"} | slots | {"slot_1_code": "F"},
            ],
            breakdown,
        ),
        "gold.dim_breakdown_slot": pa.table({"dataset_key": ["gus:RATE"], "slot": [1], "dimension_id": ["sex"]}),
        "gold.dim_measure": pa.table(
            {"measure_key": [measure, other], "measure_name": ["Rate", "Other"], "unit_key": ["pct", "pct"]}
        ),
        "gold.dim_geography": pa.table(
            {
                "geography_key": ["PL"],
                "name": ["Polska"],
                "level_name": ["country"],
                "country_key": ["PL"],
                "wojewodztwo_key": pa.array([None], text),
            }
        ),
        "gold.dim_calendar": pa.table(
            {"date_key": days, "year": [day.year for day in days], "month_label": [f"{day:%Y-%m}" for day in days]}
        ),
    }


def kpi_values(rows: pa.Table) -> list[tuple[str, str, float]]:
    """The rows of a KPI from warehouse/kpi.py, short: breakdown, year and value."""
    found = rows.select(["breakdown_json", "date_key", "value"]).to_pylist()
    return sorted((row["breakdown_json"], str(row["date_key"])[:4], row["value"]) for row in found)
