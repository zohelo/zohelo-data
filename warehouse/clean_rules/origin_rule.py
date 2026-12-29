"""Every row of a clean table names its original file in the column raw_sha256 (CLEAN-003)."""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
from pyiceberg.exceptions import NoSuchTableError

from ingestion.common import r2

COLUMN = "raw_sha256"


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes", or "no: silver.x has no raw_sha256" for a part without the column; "yes" for a table outside silver."""
    if not table.startswith("silver."):
        return "yes"
    if _has_column(new) or _kept_without(table):
        return "yes"
    return f"no: {table} has no {COLUMN}"


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One text for all tables of the schema silver without the column, by name; no text when each has it."""
    with_column = {
        row[0]
        for row in db.execute(
            "select table_name from information_schema.columns where table_schema = 'silver' and column_name = ?",
            [COLUMN],
        ).fetchall()
    }
    names = sorted(
        row[0]
        for row in db.execute(
            "select table_name from information_schema.tables where table_schema = 'silver'"
        ).fetchall()
        if row[0] not in with_column
    )
    if not names:
        return []
    return [f"{len(names)} tables without {COLUMN}: {', '.join(names)}"]


def original(source: str, digest: str) -> str:
    """The place of the original file with this SHA-256 and the day it was loaded; "not found" when there is none."""
    client = r2.storage_client()
    bucket = os.environ["STORAGE_LANDING_BUCKET_NAME"]
    entry = r2.landing_objects(client, bucket, source).get(digest)
    if entry is None:
        return "not found"
    archived = r2.archived(client, bucket, source)
    key = archived[digest]["key"] if digest in archived else entry["key"]
    latest = max(path["ingested"] for path in entry["snapshot_paths"])
    return f"{key} {latest[:4]}-{latest[4:6]}-{latest[6:8]}"


def _has_column(new: Path) -> bool:
    """Whether the Parquet file of a new part has the column."""
    return COLUMN in duckdb.read_parquet(str(new)).columns


def _kept_without(table: str) -> bool:
    """Whether the table that the part replaces stands already and has no column; without a store no table stands."""
    if "STORAGE_LAKEHOUSE_CATALOG_NAME" not in os.environ:
        return False
    try:
        fields = r2.catalog().load_table(table).schema().fields
    except NoSuchTableError:
        return False
    return COLUMN not in [field.name for field in fields]
