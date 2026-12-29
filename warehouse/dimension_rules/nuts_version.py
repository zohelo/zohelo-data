"""Rule of DIM-030: the Polish codes of series that no NUTS version of gold.bridge_nuts_version knows.

The rule only reads the tables and reports; it changes no value.
"""

from __future__ import annotations

import duckdb

UNKNOWN_QUERY = """
select
    s.source_system,
    s.geography_source_code,
    count(*) as series
from gold.dim_series as s
where s.geography_key = '_X'
    and regexp_matches(s.geography_source_code, '^PL[A-Z0-9]{1,3}$')
    and s.geography_source_code <> 'PLR'
    and s.geography_source_code not in (
        select b.from_code from gold.bridge_nuts_version as b
        union
        select b.to_code from gold.bridge_nuts_version as b
    )
group by s.source_system, s.geography_source_code
order by s.geography_source_code, s.source_system
"""


def after_build(db: duckdb.DuckDBPyConnection) -> list[str]:
    """One text per Polish code that no NUTS version knows, as "not matched, reported: <code> of <source>, <n>
    series"."""
    found = db.execute(UNKNOWN_QUERY).fetchall()
    return [f"not matched, reported: {code} of {source}, {count} series" for source, code, count in found]
