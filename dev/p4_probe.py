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

BDL_SAMPLE = [
    "P1312",
    "P1355",
    "P1358",
    "P1604",
    "P1732",
    "P1869",
    "P1876",
    "P2067",
    "P2091",
    "P2093",
    "P2262",
    "P2343",
    "P2347",
    "P2418",
    "P2670",
    "P2737",
    "P2773",
    "P2866",
    "P2878",
    "P2964",
    "P3235",
    "P3239",
    "P3248",
    "P3271",
    "P3301",
    "P3324",
    "P3429",
    "P3481",
    "P3542",
    "P3551",
    "P3553",
    "P3555",
    "P3778",
    "P3860",
    "P3872",
    "P3898",
    "P3917",
    "P3934",
    "P3954",
    "P4054",
    "P4113",
    "P4117",
    "P4221",
    "P4273",
    "P4280",
    "P4311",
    "P4332",
    "P4502",
    "P4602",
    "P4613",
]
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

    con = t.connect("10GB")

    def series_files(source, blocks, table="series"):
        state = et.state(cat.load_table(("gold", f"{source}_{table}")), "block_id")
        return t.files(t.paths_of(state, blocks))

    def bdl():
        with open("warehouse/seed_rows/map_sex/gus_bdl.csv", encoding="utf-8") as f:
            sexed = {r["source_dimension"].split(":")[0] for r in csv.DictReader(f)}
        blocks = [b for b in BDL_SAMPLE if b not in sexed]
        return {
            "sample blocks without a sex slot": len(blocks),
            "(old sex_key, series) in them": q(
                con, f"select sex_key, count(*) from {series_files('gus_bdl', blocks)} group by 1 order by 1"
            ),
        }

    step("probe bdl sample blocks without sex slot", bdl)

    def dbw():
        gcon = t.gk.connect()
        out = {}
        for dim in ("339", "1210", "1211", "91"):
            out[dim] = gcon.execute(
                """with f as (select entity_id, right(lower(nazwa_kolumny), 1) as n from r2.bronze.dbw_dictionary_items
                    where regexp_matches(lower(nazwa_kolumny), '^id_wymiar_[1-9]$') and cast(id_elementu as varchar) = ?)
                select cast(d.id_elementu as varchar), any_value(d.opis), count(distinct d.entity_id),
                    any_value(d.entity_id)
                from r2.bronze.dbw_dictionary_items as d join f on d.entity_id = f.entity_id
                    and lower(d.nazwa_kolumny) = 'id_pozycja_' || f.n
                group by 1 order by 3 desc limit 30""",
                [dim],
            ).fetchall()
        gcon.close()
        return out

    step("probe dbw sex dimensions positions", dbw)
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
