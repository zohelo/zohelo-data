"""Builds one clean table whose rows are made from several files, and compares it with what stood there before.

    made = Made(store, "eurostat_codes", "bronze.eurostat_structure_items", rows, key=["code"], today=[{...}, ...])
    made.without(), made.differences(), made.file_of("PL")

Each row of `rows` names its file by the day of its download in the field `file` ("1 May"); from it come raw_sha256,
ingested_at and source_version. The value of the first file in the calendar is the last one in the alphabet for some
days and the first for others, so neither the largest nor the smallest value is by chance the newest file.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime
from typing import Any

import pyarrow as pa

from ops.proof.store import Store

DAYS = {
    "1 April": (datetime(2026, 4, 1, 8, tzinfo=UTC), "5"),
    "1 May": (datetime(2026, 5, 1, 8, tzinfo=UTC), "f"),
    "1 June": (datetime(2026, 6, 1, 8, tzinfo=UTC), "0"),
    "1 July": (datetime(2026, 7, 1, 8, tzinfo=UTC), "9"),
}


def file(day: str) -> dict[str, Any]:
    """The columns that name the file of this day."""
    loaded, letter = DAYS[day]
    return {"raw_sha256": letter * 64, "ingested_at": loaded, "source_version": f"{loaded:%Y%m%dT%H%M%SZ}"}


def schema(columns: str, **types: Any) -> pa.Schema:
    """The columns of a table of texts; `types` names those that are something else."""
    known = {"raw_sha256": pa.string(), "ingested_at": pa.timestamp("us", tz="UTC"), "source_version": pa.string()}
    return pa.schema([(name, types.get(name, pa.string())) for name in columns.split()] + list(known.items()))


class Made:
    """The table as it was built from these rows."""

    def __init__(
        self,
        store: Store,
        model: str,
        table: str,
        rows: Iterable[dict[str, Any]],
        columns: pa.Schema,
        *,
        key: str,
        today: Iterable[dict[str, Any]],
    ) -> None:
        self.today = {row[key]: row for row in today}
        filled = [{k: v for k, v in row.items() if k != "file"} | file(row["file"]) for row in rows]
        self.files = {row["raw_sha256"] for row in filled}
        store.put(table, filled, columns)
        store.build(model)
        self.rows = store.rows(f"silver.{model}")
        self.key = key

    def without(self) -> str:
        """The rows whose raw_sha256 is none of the loaded files."""
        wrong = [row for row in self.rows if row.get("raw_sha256") not in self.files]
        return f"{len(wrong)} rows without it" if self.rows else "no rows"

    def file_of(self, value: str) -> str:
        """The day of the file that a row names."""
        found = [row.get("raw_sha256") for row in self.rows if row[self.key] == value]
        days = [day for day in DAYS if found == [file(day)["raw_sha256"]]]
        return f"file of {days[0]}" if days else f"{found}"

    def differences(self) -> str:
        """The rows that are not those of today in the columns of today."""
        found = [{name: value for name, value in row.items() if name != "raw_sha256"} for row in self.rows]
        for row in found:
            for name, value in row.items():
                if isinstance(value, datetime | date):
                    row[name] = value.isoformat()[:10]
        wrong = sum(self.today.get(row[self.key]) != row for row in found)
        return f"{wrong + abs(len(found) - len(self.today))} differences"
