"""Fills tables that a proof reads and does not build, with the columns written as words.

    from ops.proof.tables import fill

    fill(store, "silver.sejm_votings", "term int, title, yes int, voting_date date", [{"term": 10, "title": "x"}])

A column without a word is text. A column that a row leaves out is empty. `source_version` and `raw_sha256`, which every
clean table has, are added with a made-up value when the words do not name them.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

import pyarrow as pa

from ingestion.common.r2 import catalog
from ops.proof.store import Store

TYPES = {
    "text": pa.string(),
    "int": pa.int32(),
    "long": pa.int64(),
    "number": pa.float64(),
    "date": pa.date32(),
    "time": pa.timestamp("us"),
    "flag": pa.bool_(),
    "texts": pa.list_(pa.string()),
    "bytes": pa.binary(),
}
ALWAYS = {"source_version": "20260101T000000Z", "raw_sha256": "0" * 64}


def _value(word: str, value: Any) -> Any:
    """Days and times may be written as text."""
    if isinstance(value, str) and word == "date":
        return date.fromisoformat(value)
    if isinstance(value, str) and word == "time":
        return datetime.fromisoformat(value)
    return value


def fill(store: Store, table: str, columns: str, rows: Iterable[dict[str, Any]] = ()) -> None:
    """Makes the table with these columns and rows; one that exists is replaced."""
    words = {name: word or "text" for name, _, word in (part.strip().partition(" ") for part in columns.split(","))}
    added = {name: value for name, value in ALWAYS.items() if name not in words}
    schema = pa.schema([(name, TYPES[word]) for name, word in words.items()] + [(name, pa.string()) for name in added])
    filled = []
    for row in rows:
        if unknown := set(row) - set(words) - set(added):
            raise ValueError(f"{table} has no column {sorted(unknown)}")
        filled.append({**added, **{name: _value(words.get(name, "text"), value) for name, value in row.items()}})
    store.put(table, filled or [dict.fromkeys(schema.names)], schema)
    if not filled:  # DuckDB cannot read a table whose only part is empty, so the one row goes again
        catalog().load_table(table).delete()
