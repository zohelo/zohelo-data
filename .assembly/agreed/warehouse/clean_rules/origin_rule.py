"""Every row of a clean table names its original file in the column raw_sha256 (CLEAN-003)."""

from pathlib import Path

import duckdb


def before_replace(table: str, new: Path, source: list[Path]) -> str:
    """ "yes", or "no: silver.x has no raw_sha256" for a part without the column; "yes" for a table outside silver."""


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One text for all tables of the schema silver without the column, by name: "2 tables without raw_sha256: a, b";
    no text when each has it. The columns are read from the tables, not from the text of the models."""


def original(source: str, raw_sha256: str) -> str:
    """The place of the original file and the day it was loaded last, found among the receipts of the source
    (ingestion.common.r2: landing_objects and archived): "05_archive/<source>/raw/<sha256>.zst 2026-12-24"; the key in
    01_landing/ while the file is not in the archive yet; "not found" for a value without a receipt."""
