"""Checks of the areas (DIM-001): codes that differ from their names, and names that match no area.

after_build is started at the end of every build by ops/runs/find_rules.py; it changes nothing.
"""

from __future__ import annotations

import duckdb

BDL_VOIVODESHIP_LEVEL = 2
NO_AREA = "_X"
VOIVODESHIP_KEY_LENGTH = 7  # "TERC:" and two digits


def _is_voivodeship(key: str) -> bool:
    """True for the key of a voivodeship: TERC with two digits."""
    return key.startswith("TERC:") and len(key) == VOIVODESHIP_KEY_LENGTH


def _names(db: duckdb.DuckDBPyConnection) -> dict[str, set[str]]:
    """Every area key by each of its names in lower case, name_pl and name_en."""
    found: dict[str, set[str]] = {}
    rows = db.execute("select geography_key, name_pl, name_en from gold.dim_geography").fetchall()
    for key, name_pl, name_en in rows:
        for name in (name_pl, name_en):
            if name:
                found.setdefault(name.lower(), set()).add(key)
    return found


def _unmatched(db: duckdb.DuckDBPyConnection, names: dict[str, set[str]]) -> list[str]:
    """One line for each source and code of gold.dim_series without an area, with the areas its name could be."""
    rows = db.execute(
        "select distinct source_system, geography_source_code from gold.dim_series "
        "where geography_key = ? order by source_system, geography_source_code",
        [NO_AREA],
    ).fetchall()
    lines: list[str] = []
    for source, code in rows:
        keys = sorted(names.get(code.lower(), set()))
        listed = f": {', '.join(keys)}" if keys else ""
        lines.append(f'not matched, {len(keys)} possible areas listed: {source} "{code}"{listed}')
    return lines


def _different(db: duckdb.DuckDBPyConnection, names: dict[str, set[str]]) -> list[str]:
    """One line for each unit of BDL of level 2 whose name is the name of another voivodeship."""
    rows = db.execute(
        "select unit_id, name from silver.bdl_units where level = ? and name is not null order by unit_id",
        [BDL_VOIVODESHIP_LEVEL],
    ).fetchall()
    lines: list[str] = []
    for unit_id, name in rows:
        key = f"TERC:{unit_id[2:4]}"
        for other in sorted(names.get(name.lower(), set())):
            if other != key and _is_voivodeship(other):
                lines.append(f'gus_bdl {unit_id} is {key}, listed as different: its name "{name}" is {other}')
    return lines


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """Lines for the areas not matched and the codes that differ from their names, in order of source and code."""
    names = _names(db)
    return _unmatched(db, names) + _different(db, names)
