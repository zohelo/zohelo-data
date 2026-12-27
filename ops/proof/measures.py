"""The lists behind gold.dim_measure and gold.dim_indicator with made-up rows, so that a proof about measures does not
change when a KPI, a unit or a subject of the product does.

    put_lists(store, indicator_subject=[{"source_system": "gus_dbw", "measure_key_pattern": "", "domain_key": "x"}])
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ops.proof import store as stores

LISTS = {
    "kpi": "kpi_key name_en name_pl unit_key",
    "kpi_measure": "kpi_key source_system measure_key_pattern definition priority unit_key",
    "unit": "unit_key symbol name_en name_pl is_rate base_unit_key factor symbol_en",
    "unit_map": "source_system unit_code measure_key_pattern unit_key",
    "indicator_additivity": "source_system measure_key_pattern additivity evidence",
    "indicator_subject": "source_system measure_key_pattern domain_key evidence",
    "domain": "domain_key level parent_key name_en name_pl csa_code sort subject_area",
    "measure_name": "measure_key name_pl name_en unclear",
}
UNITS = [
    ("number", False, "number", 1.0),
    ("thousand", False, "number", 1000.0),
    ("percent", True, "percent", 1.0),
]
SUBJECTS = [
    ("labour", "domain", None, None),
    ("labour.employment", "group", "labour", "labour_market"),
    ("labour.wages", "group", "labour", "labour_market"),
    ("health", "domain", None, None),
    ("health.status", "group", "health", "health"),
]


def put_lists(store: stores.Store, **lists: Iterable[dict[str, Any]]) -> None:
    """Makes all lists of LISTS with these rows; a list that is not given has its rows of below or one that nothing
    matches. A list stands in meta, before OPER-033 in gold: it is put into both."""
    import pyarrow as pa

    kinds = {"priority": pa.int64(), "sort": pa.int64(), "is_rate": pa.bool_(), "factor": pa.float64()}
    given: dict[str, list[dict[str, Any]]] = {name: [dict(row) for row in rows] for name, rows in lists.items()}
    given.setdefault(
        "unit", [{"unit_key": u, "name_en": u, "is_rate": r, "base_unit_key": b, "factor": f} for u, r, b, f in UNITS]
    )
    given.setdefault(
        "domain", [{"domain_key": k, "level": v, "parent_key": p, "subject_area": a} for k, v, p, a in SUBJECTS]
    )
    for name, columns in LISTS.items():
        rows = given.get(name) or [{columns.split()[0]: "none", "source_system": "none"}]
        schema = pa.schema([(column, kinds.get(column, pa.string())) for column in columns.split()])
        full = [{column: row.get(column) for column in columns.split()} for row in rows]
        for group in ("gold", "meta"):
            store.put(f"{group}.{name}", full, schema)
