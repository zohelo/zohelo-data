"""Rules of gold.dim_organisation, read after each build: what the registers say about the organisations (DIM-037)."""

from __future__ import annotations

import duckdb

NUMBERS = ("krs", "regon", "nip", "lei")


def _count(db: duckdb.DuckDBPyConnection, sql: str) -> int:
    """The one number that a query of one count gives."""
    count: int = db.execute(sql).fetchone()[0]
    return count


def _differing(db: duckdb.DuckDBPyConnection) -> list[str]:
    """The line about the organisations whose registers differ; no line when none does."""
    count = _count(db, "select count(*) from gold.dim_organisation where is_current and registers_differ")
    if not count:
        return []
    return [f"registers differ: {count} organisation{'' if count == 1 else 's'}"]


def _shared(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One line for each number that two or more rows carry, in the order krs, regon, nip, lei."""
    lines: list[str] = []
    for column in NUMBERS:
        rows = db.execute(
            f"select {column}, count(*) from gold.dim_organisation "
            f"where is_current and {column} is not null "
            f"group by {column} having count(*) > 1 order by {column}"
        ).fetchall()
        lines.extend(f"in two organisations: {column} {value}" for value, _ in rows)
    return lines


def _sole_traders(db: duckdb.DuckDBPyConnection) -> list[str]:
    """The line about the GLEIF records of sole traders, which are counted only; no line when there are none."""
    count = _count(db, "select count(*) from silver.gleif_legal_entities where entity_category = 'SOLE_PROPRIETOR'")
    if not count:
        return []
    return [f"counted only: {count} sole trader{'' if count == 1 else 's'} of gleif"]


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """The lines about the registers of gold.dim_organisation, each only when there is something to say."""
    return [*_differing(db), *_shared(db), *_sole_traders(db)]
