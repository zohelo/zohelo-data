"""Dev probe (read-only): GUS DBW territory position labels (gold lane, #2873 gold queue item 2, open decision 6 of
docs/gold-coverage.md).

Reads the id_pozycja_<k> rows of every dictionary file (bronze.dbw_dictionary_items), three columns per position of
every Silver file (silver.dbw_observations), and production gold.map_geography (gus_dbw) and gold.dim_geography.
Picks each block's territorial slot with the current rule (warehouse/entity/gold_gus_dbw_areas.sql, block-wise) and
annotates: label forms, position-id stability across blocks, Silver rows by form and by today's map, and how far a
name rule from dim_geography (powiats 'POWIAT ' || upper(name_pl), unique names only) would reach. Writes nothing.
At most 10 annotations. Deleted before merge.

python -m dev.dbw_areas_probe
"""

from __future__ import annotations

import json
import os
import time
import traceback

import duckdb
import pyarrow.compute as pc

from ingestion.common.r2 import catalog, req
from warehouse import observations as obs

CHUNK = 300
WOJ = (
    "'POLSKA','DOLNOŚLĄSKIE','KUJAWSKO-POMORSKIE','LUBELSKIE','LUBUSKIE','ŁÓDZKIE','MAŁOPOLSKIE','MAZOWIECKIE',"
    "'OPOLSKIE','PODKARPACKIE','PODLASKIE','POMORSKIE','ŚLĄSKIE','ŚWIĘTOKRZYSKIE','WARMIŃSKO-MAZURSKIE',"
    "'WIELKOPOLSKIE','ZACHODNIOPOMORSKIE'"
)


def connect():
    con = duckdb.connect()
    con.execute("SET memory_limit = '10GB'; SET preserve_insertion_order = false; SET threads = 8")
    con.execute("INSTALL httpfs; LOAD httpfs")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
    con.execute(
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    return con


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "], union_by_name=true)"


def note(title: str, data) -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice title={title}::{message}", flush=True)
    else:
        print(f"[notice] {title}: {message}", flush=True)


def main() -> None:
    started = time.monotonic()
    cat = catalog()
    blocks = obs.silver_blocks(cat, "gus_dbw")
    con = connect()
    silver_paths = sorted({p for b in blocks.values() for p in b["paths"]})
    dict_paths = sorted({p for b in blocks.values() for p in b.get("with", {}).get("dictionary", [])})
    schema_d = con.execute(f"describe select * from {files(dict_paths[:1])}").fetchall()
    schema_s = con.execute(f"describe select * from {files(silver_paths[:1])}").fetchall()
    con.execute("create table d (entity_id varchar, slot integer, element_id varchar, label varchar)")
    for i in range(0, len(dict_paths), CHUNK):
        con.execute(
            f"insert into d select distinct entity_id, cast(right(lower(nazwa_kolumny), 1) as integer), id_elementu, "
            f"opis from {files(dict_paths[i : i + CHUNK])} "
            "where regexp_matches(lower(nazwa_kolumny), '^id_pozycja_[1-9]$')"
        )
    unnest_k = ", ".join(str(k) for k in range(1, 10))
    unnest_p = ", ".join(f"position_{k}_id" for k in range(1, 10))
    con.execute("create table s (entity_id varchar, slot integer, position_id bigint, n bigint, nv bigint)")
    for i in range(0, len(silver_paths), CHUNK):
        con.execute(
            f"insert into s select entity_id, k, p, count(*), count(v) from (select entity_id, value as v, "
            f"unnest([{unnest_k}]) as k, unnest([{unnest_p}]) as p from {files(silver_paths[i : i + CHUNK])}) "
            "where p is not null group by all"
        )
    read_s = round(time.monotonic() - started)
    con.execute(
        "create macro blk(e) as regexp_replace(regexp_replace(e, '^([0-9]+_[0-9]+_[0-9]+)_[0-9]{4}(_[0-9]{1,3})_pl$', "
        "'\\1\\2_pl'), '(_[0-9]{4})?_pl$', '')"
    )
    geo = cat.load_table(("gold", "dim_geography")).scan(
        selected_fields=("geography_key", "level_name", "name_pl", "parent_key", "terc_code")
    ).to_arrow()
    gm = cat.load_table(("gold", "map_geography")).scan(
        selected_fields=("source_system", "source_code", "geography_key")
    ).to_arrow()
    gm = gm.filter(pc.equal(gm.column("source_system"), "gus_dbw"))
    con.register("geo_a", geo)
    con.register("gm_a", gm)
    con.execute("create table geo as select * from geo_a")
    con.execute("create table gm as select distinct source_code, geography_key from gm_a")
    # positions per block (labels as the block's newest file words them), territorial slot per block
    con.execute(
        "create table pos as select blk(entity_id) as block_id, slot, try_cast(element_id as bigint) as position_id, "
        "coalesce(upper(trim(arg_max(label, entity_id))), '') as name, count(distinct label) as wordings "
        "from d group by all"
    )
    con.execute(
        f"""create table terr as
        with slots as (
            select block_id, slot, count(*) as positions,
                   count(*) filter (where name in ({WOJ}) or regexp_matches(name, '^(MAKROREGION|REGION|PODREGION|POWIAT) '))
                       as area_positions
            from pos where position_id is not null group by all)
        select block_id, slot from slots where area_positions > 0
        qualify row_number() over (partition by block_id order by area_positions desc,
                                   area_positions / positions desc, slot) = 1"""
    )
    con.execute(
        "create table tp as select p.*, coalesce(m.geography_key, '_X') as key_now from pos as p "
        "join terr using (block_id, slot) left join gm as m on m.source_code = p.name where p.position_id is not null"
    )
    con.execute(
        "create table tr as select blk(s.entity_id) as block_id, s.slot, s.position_id, sum(s.n) as n, sum(s.nv) as nv "
        "from s join terr on terr.block_id = blk(s.entity_id) and terr.slot = s.slot group by all"
    )
    con.execute("create table tpr as select tp.*, coalesce(tr.nv, 0) as nv from tp left join tr using (block_id, slot, position_id)")
    con.execute(
        "create macro form(n) as case when n in (" + WOJ + ") then 'POLSKA|WOJ' "
        "when regexp_matches(n, '^(MAKROREGION|REGION|PODREGION|POWIAT|GMINA|MIASTO|M\\.|M\\.ST\\.|DZIELNICA|DELEGATURA|OBSZAR|WIEŚ|MIASTA|KONTYNENT|PODREGIONY|REGIONY) ') "
        "then split_part(n, ' ', 1) else 'OTHER' end"
    )
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    note(
        "dbw areas 1 summary",
        {
            "blocks": len(blocks),
            "silver_files": len(silver_paths),
            "dict_files": len(dict_paths),
            "dict_schema": [r[0] for r in schema_d],
            "silver_schema": [r[0] for r in schema_s][:30],
            "blocks_with_territory": q("select count(*) from terr")[0][0],
            "silver_rows_with_value_in_territory_blocks": q("select sum(nv) from tpr")[0][0],
            "by_key_now": q("select key_now = '_X', count(distinct name), count(*), sum(nv) from tpr group by 1"),
            "map_rows_gus_dbw": q("select count(*), count(*) filter (where geography_key <> '_X') from gm")[0],
            "read_s": read_s,
        },
    )
    note(
        "dbw areas 2 forms (form, mapped now, names, block positions, distinct ids, rows with value)",
        q(
            "select form(name), key_now <> '_X', count(distinct name), count(*), count(distinct position_id), sum(nv) "
            "from tpr group by all order by 6 desc"
        ),
    )
    note(
        "dbw areas 3 id stability",
        {
            "ids_with_2plus_names": q(
                "select count(*) from (select position_id from pos group by 1 having count(distinct name) > 1)"
            )[0][0],
            "ids_2plus_names_sample": q(
                "select position_id, list(distinct name)[1:4] from pos group by 1 having count(distinct name) > 1 limit 12"
            ),
            "territory_names_with_2plus_ids": q(
                "select count(*) from (select name from tp group by 1 having count(distinct position_id) > 1)"
            )[0][0],
            "territory_2plus_ids_sample": q(
                "select name, count(distinct position_id), list(distinct position_id)[1:5] from tp group by 1 "
                "having count(distinct position_id) > 1 order by 2 desc limit 15"
            ),
            "positions_with_2plus_wordings": q("select count(*) from pos where wordings > 1")[0][0],
        },
    )
    # candidate name rule for powiats from dim_geography (current TERC)
    con.execute(
        "create table cand as select 'POWIAT ' || upper(name_pl) as name, count(*) as units, "
        "min(geography_key) as geography_key, list(geography_key) as keys from geo where level_name = 'powiat' group by 1"
    )
    note(
        "dbw areas 4 powiat rule (TERC powiats, unique generated names, territory POWIAT names: matched unique, ambiguous, unmatched)",
        {
            "terc_powiats": q("select count(*) from geo where level_name = 'powiat'")[0][0],
            "generated_unique": q("select count(*) filter (where units = 1), count(*) filter (where units > 1) from cand")[0],
            "ambiguous_generated": q("select name, keys from cand where units > 1 order by 1"),
            "dbw_powiat_names": q(
                "select count(distinct t.name), count(distinct t.name) filter (where c.units = 1), "
                "count(distinct t.name) filter (where c.units > 1), count(distinct t.name) filter (where c.name is null), "
                "sum(t.nv) filter (where c.units = 1), sum(t.nv) filter (where c.units > 1), "
                "sum(t.nv) filter (where c.name is null) from tpr as t left join cand as c using (name) "
                "where form(t.name) = 'POWIAT'"
            )[0],
            "terc_powiats_not_in_dbw": q(
                "select count(*) from cand where name not in (select name from tp)"
            )[0][0],
        },
    )
    note(
        "dbw areas 5 POWIAT names unmatched (name, ids, blocks, rows with value)",
        q(
            "select t.name, count(distinct t.position_id), count(distinct t.block_id), sum(t.nv) from tpr as t "
            "left join cand as c using (name) where form(t.name) = 'POWIAT' and c.name is null group by 1 order by 4 desc limit 70"
        ),
    )
    note(
        "dbw areas 6 ambiguous POWIAT names in DBW (name, position ids, blocks per id)",
        q(
            "select t.name, t.position_id, count(distinct t.block_id), sum(t.nv) from tpr as t join cand as c using (name) "
            "where c.units > 1 group by 1, 2 order by 1, 2"
        ),
    )
    note(
        "dbw areas 7 other unmapped names by rows (form, name, ids, blocks, rows with value)",
        q(
            "select form(name), name, count(distinct position_id), count(distinct block_id), sum(nv) from tpr "
            "where key_now = '_X' and form(name) <> 'POWIAT' group by 1, 2 order by 5 desc limit 70"
        ),
    )
    note(
        "dbw areas 8 non-territory slots that hold area-like names (sample) and gmina-like forms",
        {
            "gmina_like": q(
                "select name, count(distinct position_id), count(distinct block_id) from tp "
                "where regexp_matches(name, '^(GMINA|M\\. |MIASTO |DZIELNICA )') group by 1 order by 3 desc limit 25"
            ),
            "terc_gmina_name_sample": q(
                "select name_pl, terc_code from geo where level_name = 'gmina' using sample 10 rows"
            ),
            "terc_city_powiat_sample": q(
                "select name_pl, terc_code from geo where level_name = 'powiat' and cast(substr(terc_code, 3, 2) as int) >= 61 limit 10"
            ),
        },
    )
    note(
        "dbw areas 9 map rows now (source_code, key) sample of mapped and blocks per territory slot size",
        {
            "mapped_sample": q("select source_code, geography_key from gm where geography_key <> '_X' order by 1 limit 40"),
            "territory_size": q(
                "select case when c < 20 then '<20' when c < 100 then '20-99' when c < 400 then '100-399' else '400+' end, "
                "count(*) from (select block_id, count(*) as c from tp group by 1) group by 1 order by 1"
            ),
        },
    )
    note("dbw areas 10 done", {"minutes": round((time.monotonic() - started) / 60, 1)})


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        note("dbw areas probe failed", {"error": f"{type(exc).__name__}: {exc}"[:1500], "trace": traceback.format_exc()[-2000:]})
        raise
