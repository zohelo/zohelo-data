"""The report of the codes without a match, printed after each build (DIM-035).

after_build reads meta.unmatched_code and gives one text per source with codes to count, which ops/runs/find_rules.py
puts in the summary of the run.
"""

from __future__ import annotations

import duckdb

QUERY = "select source_system, kind, not_matched, codes from meta.unmatched_code order by source_system, kind"


def _line(source: str, kinds: list[tuple[str, int, str]]) -> str:
    """The text of one source: its total and each kind that has codes to count."""
    total = sum(count for _, count, _ in kinds)
    parts = [f"{kind}: {codes}" for kind, _, codes in kinds]
    return f"{source}: {total} not matched ({'; '.join(parts)})"


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One text per source with codes not matched, in the order of the sources and then of the kinds."""
    rows = db.execute(QUERY).fetchall()
    by_source: dict[str, list[tuple[str, int, str]]] = {}
    for source, kind, count, codes in rows:
        if count > 0:
            by_source.setdefault(source, []).append((kind, count, codes))
    return [_line(source, kinds) for source, kinds in by_source.items()]
