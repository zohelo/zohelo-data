"""Rule of DIM-005: the units that gold.dim_unit does not list, reported after the build."""

from __future__ import annotations

import duckdb

QUERY = "select unit_key, sources from gold.dim_unit where not is_listed order by unit_key"


def _name(unit_key: str, sources: list[str]) -> str:
    """The unit and the sources that use it, as "widgets (ilostat, oecd)"."""
    return f"{unit_key} ({', '.join(sources)})"


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One text with the units that are not listed, in the order of their keys; an empty list when there are none."""
    rows = db.execute(QUERY).fetchall()
    if not rows:
        return []
    names = ", ".join(_name(unit_key, sources) for unit_key, sources in rows)
    noun = "unit" if len(rows) == 1 else "units"
    return [f"{len(rows)} unknown {noun}: {names}"]
