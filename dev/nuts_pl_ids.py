"""Dev probe (read-only): production gold.map_geography rows of the Eurostat codes PL82* to PL9*, and the GEO codes
starting with PL that carry more than one name. Deleted before merge.

python -m dev.nuts_pl_ids
"""

from __future__ import annotations

import duckdb
from pyiceberg.expressions import EqualTo

from dev.nuts_pl_trial import note
from ingestion.common.r2 import catalog


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    m = cat.load_table(("gold", "map_geography")).scan(row_filter=EqualTo("source_system", "eurostat")).to_arrow()
    con.register("m", m)
    c = cat.load_table(("silver", "eurostat_codes")).scan(
        row_filter=EqualTo("codelist_id", "GEO"), selected_fields=("code", "name_en")
    ).to_arrow()
    con.register("c", c)
    note(
        "nuts ids 1 map rows PL82 to PL9 (code, key, names)",
        [list(r) for r in con.execute(
            "select m.source_code, m.geography_key, list(distinct c.name_en) from m join c on c.code = m.source_code "
            "where m.source_code >= 'PL82' and m.source_code < 'PLA' group by 1, 2 order by 1"
        ).fetchall()],
    )
    note(
        "nuts ids 2 PL codes with more than one name (code, names)",
        [list(r) for r in con.execute(
            "select code, list(distinct name_en) from c where code like 'PL%' group by 1 "
            "having count(distinct name_en) > 1 order by 1"
        ).fetchall()],
    )


if __name__ == "__main__":
    main()
