"""Read-only probe for the P3 PR 4 trial findings (#3655): declared sources lookup, BDL/DBW sex keys, any_value.

Reads production gold and Silver; writes nothing. Deleted before merge. python -m dev.p4_probe
"""

from __future__ import annotations

import csv
import traceback

from dev import p4_trial as t
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog
from warehouse import observations as obs

BDL_DIFF = ["P1355", "P1604", "P1732", "P2670", "P2878", "P3248"]
DBW_SAMPLE = [
    "1493_1204_93_4",
    "569_469_207_4",
    "595_1197_93_5",
    "596_127_142_4",
    "596_157_93_4",
    "1066_1053_143_4",
    "1100_852_250_4",
    "1112_850_266_4",
    "1258_29_288_2",
    "1340_710_288_2",
    "1450_693_288_2",
    "1456_710_288_2",
    "1471_1191_95_4",
    "1478_693_288_2",
    "1528_1229_134_4",
    "1602_1325_360_4",
    "1602_1325_362_4",
    "1640_143_93_4",
    "1644_143_93_4",
    "169_798_117_1",
    "17_429_93_4",
    "184_776_117_1",
    "18_1193_93_4",
    "18_1197_93_4",
    "190_819_264_1",
    "197_834_95_1",
    "246_566_98_4",
    "275_618_94_4",
    "275_618_99_4",
    "277_621_93_4",
    "280_629_98_4",
    "28_1216_142_4",
    "307_485_180_3",
    "337_184_123_4",
    "375_1242_5_1",
    "376_1242_183_1",
    "381_118_94_2",
    "571_16_2_1",
    "574_16_2_1",
    "580_239_152_4",
    "593_1216_275_5",
    "596_489_93_4",
    "598_1193_142_4",
    "600_1193_142_5",
    "678_295_98_4",
    "756_157_93_4",
    "766_126_123_4",
    "93_179_5_4",
    "94_1303_39_4",
    "963_638_93_4",
]


def q(con, sql, limit=None):
    rows = con.execute(sql).fetchall()
    return rows[:limit] if limit else rows


def step(name, fn):
    try:
        t.log(name, fn())
    except Exception:
        t.log(name, {"error": traceback.format_exc()[-2500:]})


def main() -> int:
    cat = catalog()

    def declared():
        out = {}
        gold_tables = {x[1] for x in cat.list_tables("gold")}
        for source in t.DECLARED:
            spec = obs.SOURCES[source]
            item = {"silver_tables": {}, "gold_tables": sorted(x for x in gold_tables if x.startswith(source + "_"))}
            for block, (table_id, _) in spec["tables"].items():
                item["silver_tables"][block] = [".".join(table_id), cat.table_exists(table_id)]
            for name, fn in (
                ("silver_blocks", lambda s=source: len(obs.silver_blocks(cat, s))),
                ("prod_silver", lambda s=source: len(t.prod_silver(cat, s))),
            ):
                try:
                    item[name] = fn()
                except Exception as exc:
                    item[name] = f"{type(exc).__name__}: {str(exc)[:160]}"
            out[source] = item
        return out

    step("probe declared", declared)
    con = t.connect("10GB")

    def series_files(source, blocks, table="series"):
        state = et.state(cat.load_table(("gold", f"{source}_{table}")), "block_id")
        return t.files(t.paths_of(state, blocks))

    def bdl():
        rows = list(csv.DictReader(open("warehouse/seed_rows/map_sex/gus_bdl.csv", encoding="utf-8")))
        slots = sorted({r["source_dimension"] for r in rows})
        blocks = sorted({s.split(":")[0] for s in slots})
        con.execute(
            "create or replace temp table sexslot as select split_part(s, ':', 1) as block_id, "
            "split_part(s, ':', 2) as dim from (select unnest(?::varchar[]) as s)",
            [slots],
        )
        con.execute(
            f"create or replace temp table bs as select block_id, series_key, breakdown_json, sex_key, "
            f"is_total from {series_files('gus_bdl', blocks)}"
        )
        con.execute("""create or replace temp table bp as
            select s.*, (select count(*) from sexslot x where x.block_id = s.block_id
                         and json_extract_string(s.breakdown_json, '$.' || x.dim) is not null) as sex_pairs
            from bs as s""")
        return {
            "blocks_with_sex_slot": len(blocks),
            "series": q(con, "select count(*) from bp")[0][0],
            "(old sex_key, has sex pair, is_total, series)": q(
                con, "select sex_key, sex_pairs > 0, is_total, count(*) from bp group by all order by all"
            ),
            "examples without pair (block, breakdown, old sex)": q(
                con,
                "select block_id, breakdown_json, sex_key, count(*) from bp where sex_pairs = 0 "
                "group by all order by 4 desc limit 25",
            ),
            "blocks with series lacking the pair": q(
                con, "select count(distinct block_id) from bp where sex_pairs = 0"
            )[0][0],
            "two sex slots in a block": q(
                con, "select block_id, list(dim) from sexslot group by 1 having count(*) > 1"
            ),
        }

    step("probe bdl sex", bdl)

    def dbw():
        mapped = list(csv.DictReader(open("warehouse/seed_rows/map_sex/gus_dbw.csv", encoding="utf-8")))
        con.execute(
            "create or replace temp table m as select * from (select unnest(?::varchar[]) as d, "
            "unnest(?::varchar[]) as c, unnest(?::varchar[]) as k)",
            [
                [r["source_dimension"] for r in mapped],
                [r["source_code"] for r in mapped],
                [r["sex_key"] for r in mapped],
            ],
        )
        con.execute(
            f"create or replace temp table ds as select block_id, series_key, breakdown_json, sex_key "
            f"from {series_files('gus_dbw', DBW_SAMPLE)}"
        )
        con.execute("""create or replace temp table dp as
            select s.block_id, s.series_key, s.sex_key, e.key as d, e.value ->> '$' as c
            from ds as s, json_each(s.breakdown_json) as e""")
        con.execute("""create or replace temp table lost as
            select s.* from ds as s where s.sex_key in ('M', 'F')
            and not exists (select 1 from dp join m on dp.d = m.d and dp.c = m.c
                            where dp.series_key = s.series_key and m.k = s.sex_key)""")
        pairs = q(
            con,
            """select dp.block_id, dp.d, dp.c, any_value(dp.sex_key), count(*) from dp
            join lost using (series_key) group by all order by 5 desc limit 40""",
        )
        ids = sorted({str(p[1]) for p in pairs} | {str(p[2]) for p in pairs})
        gcon = t.gk.connect()
        labels = gcon.execute(
            """select regexp_replace(lower(nazwa_kolumny), '_[1-9]$', ''), cast(id_elementu as varchar), any_value(opis)
            from r2.bronze.dbw_dictionary_items where cast(id_elementu as varchar) in (select unnest(?::varchar[]))
            and regexp_matches(lower(nazwa_kolumny), '^id_(wymiar|pozycja)_[1-9]$') group by all order by all""",
            [ids],
        ).fetchall()
        sexdims = gcon.execute(
            """select cast(id_elementu as varchar), any_value(opis), count(distinct entity_id)
            from r2.bronze.dbw_dictionary_items where regexp_matches(lower(nazwa_kolumny), '^id_wymiar_[1-9]$')
            and (lower(opis) like '%płeć%' or lower(opis) like '%plec%' or lower(opis) like '%płci%')
            group by 1 order by 1"""
        ).fetchall()
        gcon.close()
        return {
            "lost M/F series in sample (old sex, series)": q(con, "select sex_key, count(*) from lost group by 1"),
            "their pairs (block, dim, position, old sex, series)": pairs,
            "labels": labels,
            "dimensions named płeć in all of DBW (id, label, files)": sexdims,
        }

    step("probe dbw sex", dbw)

    def versions():
        out = {}
        for source, blocks in (("gus_bdl", BDL_DIFF), ("gus_dbw", DBW_SAMPLE[:5] + DBW_SAMPLE[5:12])):
            out[source] = q(
                con,
                f"""select block_id, count(distinct series_key),
                count(distinct series_key) filter (where nv > 1), count(distinct series_key) filter (where nr > 1)
                from (select block_id, series_key, count(distinct source_version) as nv,
                      count(distinct raw_sha256) as nr from {series_files(source, blocks, "observations")}
                      group by all) group by 1 order by 1""",
            )
        return {"(block, series, series with >1 source_version, >1 raw_sha256)": out}

    step("probe versions within a series", versions)

    def eurostat():
        blocks = ["LFSA_EGAN", "HLTH_CD_YCDRM", "MIGR_DUBDO", "TOUR_DEM_EXSEX", "HLTH_SILC_08", "LFSQ_EGACOB"]
        return q(
            con,
            f"""select block_id, sex_key, json_extract_string(breakdown_json, '$.sex') as sex, count(*)
            from {series_files("eurostat", blocks)} group by all order by all""",
        )

    step("probe eurostat sex codes", eurostat)
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
