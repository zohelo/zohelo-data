"""Report of the codes that no shared list knows: one text per source with something to count (DIM-008)."""

from __future__ import annotations

import duckdb

QUERY = "select source_system, kind, not_matched, codes from meta.unmatched_code order by source_system, kind"


def _text(source: str, rows: list[tuple[str, int, str | None]]) -> str:
    """The line of one source: its total and the codes of each kind that has some."""
    total = sum(count for _, count, _ in rows)
    parts = "; ".join(f"{kind}: {codes}" for kind, count, codes in rows if count)
    return f"{source}: {total} not matched ({parts})"


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One text per source with a code not matched, in the order of the sources."""
    by_source: dict[str, list[tuple[str, int, str | None]]] = {}
    for source, kind, count, codes in db.execute(QUERY).fetchall():
        by_source.setdefault(source, []).append((kind, count, codes))
    return [_text(source, rows) for source, rows in by_source.items() if any(count for _, count, _ in rows)]
