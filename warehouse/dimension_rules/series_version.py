"""After a build: the Polish regions of series that no NUTS version names, one text per source (DIM-004)."""

from __future__ import annotations

import re

import duckdb

REGION = re.compile(r"PL(?!R)[A-Z0-9]{1,3}")  # Polish regions: three to five characters, not the polar PLR


def _series(db: duckdb.DuckDBPyConnection) -> list[tuple[str, str]]:
    """The source and the area code of every series without a NUTS version, in the order of the source."""
    rows = db.execute(
        "select source_system, geography_source_code from gold.dim_series where nuts_version is null order by 1, 2"
    ).fetchall()
    return [(source, code) for source, code in rows]


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One text per source: the Polish regions without a NUTS version, with the number of their series."""
    by_source: dict[str, list[str]] = {}
    for source, code in _series(db):
        if REGION.fullmatch(code):
            by_source.setdefault(source, []).append(code)
    return [
        f"without a NUTS version: {len(codes)} series of {source} ({', '.join(sorted(set(codes)))})"
        for source, codes in by_source.items()
    ]
