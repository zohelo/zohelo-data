"""Dev probe (read-only): the voivodeship of each DBW powiat position by its place in the dictionary files (gold queue
item 2, open decision 6). In a dictionary file the positions of a territorial slot follow source_row_number; a powiat
is taken to belong to the last voivodeship listed before it. The rule is checked on the powiats whose name is unique
in TERC, then applied to the ten names two TERC powiats share. Reads dictionary files and gold.dim_geography only.
Deleted before merge.

python -m dev.dbw_areas_evidence
"""

from __future__ import annotations

import time
import traceback

from dev.dbw_areas_probe import CHUNK, WOJ, connect, files, note
from ingestion.common.r2 import catalog
from warehouse import observations as obs


def main() -> None:
    started = time.monotonic()
    cat = catalog()
    blocks = obs.silver_blocks(cat, "gus_dbw")
    con = connect()
    dict_paths = sorted({p for b in blocks.values() for p in b.get("with", {}).get("dictionary", [])})
    con.execute(
        "create table d (entity_id varchar, slot integer, row_no bigint, position_id bigint, name varchar)"
    )
    for i in range(0, len(dict_paths), CHUNK):
        con.execute(
            f"insert into d select entity_id, cast(right(lower(nazwa_kolumny), 1) as integer), source_row_number, "
            f"try_cast(id_elementu as bigint), upper(trim(opis)) from {files(dict_paths[i : i + CHUNK])} "
            "where regexp_matches(lower(nazwa_kolumny), '^id_pozycja_[1-9]$')"
        )
    geo = cat.load_table(("gold", "dim_geography")).scan(
        selected_fields=("geography_key", "level_name", "name_pl", "parent_key")
    ).to_arrow()
    con.register("geo", geo)
    con.execute(
        "create table cand as select 'POWIAT ' || upper(name_pl) as name, count(*) as units, "
        "min(geography_key) as geography_key, min(parent_key) as parent_key, list(geography_key) as keys "
        "from geo where level_name = 'powiat' and cast(substr(geography_key, 8, 2) as integer) < 61 group by 1"
    )
    con.execute(
        "create table woj as select upper(name_pl) as name, geography_key from geo where level_name = 'wojewodztwo'"
    )
    con.execute(
        f"""create table ordered as
        select d.*, last_value(case when d.name in ({WOJ}) and d.name <> 'POLSKA' then d.name end ignore nulls)
                    over (partition by d.entity_id, d.slot order by d.row_no rows between unbounded preceding and current row)
               as last_woj
        from d semi join (select distinct entity_id, slot from d where name like 'POWIAT %') as x
            on x.entity_id = d.entity_id and x.slot = d.slot"""
    )
    con.execute(
        "create table pw as select o.entity_id, o.position_id, o.name, o.last_woj, w.geography_key as woj_key "
        "from ordered as o left join woj as w on w.name = o.last_woj where o.name like 'POWIAT %'"
    )
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    note(
        "dbw evidence 1 rule check on unique land powiats (files, rows, agree, disagree, no voivodeship before)",
        {
            "check": q(
                "select count(distinct pw.entity_id), count(*), count(*) filter (where pw.woj_key = c.parent_key), "
                "count(*) filter (where pw.woj_key <> c.parent_key), count(*) filter (where pw.woj_key is null) "
                "from pw join cand as c using (name) where c.units = 1"
            )[0],
            "disagree_sample": q(
                "select pw.name, pw.last_woj, c.parent_key, count(*) from pw join cand as c using (name) "
                "where c.units = 1 and pw.woj_key <> c.parent_key group by all order by 4 desc limit 10"
            ),
            "city_powiats": q(
                "select count(*), count(*) filter (where woj_key is not null) from pw where name like 'POWIAT M. %'"
            )[0],
        },
    )
    note(
        "dbw evidence 2 ambiguous names (name, position id, voivodeship before it, files, candidate keys, parents)",
        q(
            "select pw.name, pw.position_id, pw.woj_key, count(distinct pw.entity_id), any_value(c.keys) "
            "from pw join cand as c using (name) where c.units > 1 group by 1, 2, 3 order by 1, 2, 4 desc"
        ),
    )
    note(
        "dbw evidence 3 parents of ambiguous candidates and Wałbrzych/Warszawa ids",
        {
            "parents": q(
                "select 'POWIAT ' || upper(name_pl), geography_key, parent_key from geo where level_name = 'powiat' "
                "and 'POWIAT ' || upper(name_pl) in (select name from cand where units > 1) order by 1, 2"
            ),
            "walbrzych_warszawa": q(
                "select name, position_id, woj_key, count(distinct entity_id), min(entity_id), max(entity_id) from pw "
                "where name in ('POWIAT M. WAŁBRZYCH', 'POWIAT WAŁBRZYSKI', 'POWIAT M. WARSZAWA', 'POWIAT M. ST. WARSZAWA', "
                "'POWIAT WARSZAWSKI') group by 1, 2, 3 order by 1, 2"
            ),
            "minutes": round((time.monotonic() - started) / 60, 1),
        },
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        note("dbw evidence failed", {"error": f"{type(exc).__name__}: {exc}"[:1500], "trace": traceback.format_exc()[-2000:]})
        raise
