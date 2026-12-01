"""Dev trial (read-only): the Polish NUTS codes of Eurostat (gold queue item 3, open decision 3 of
docs/gold-coverage.md). Lists every GEO code that starts with PL with all its names (silver.eurostat_codes), its
area in production gold.map_geography, the podregions of gold.dim_geography, and where each code occurs in the
loaded data: gold.eurostat_geography when the per-block load holds blocks, and the geo_code column of the Eurostat
Silver files (one column, PL codes only). Writes nothing to R2; full lists go to the run's output files.
At most 10 annotations. Deleted before merge.

python -m dev.nuts_pl_trial
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
import traceback

import duckdb
from pyiceberg.expressions import EqualTo

from ingestion.common.r2 import catalog
from warehouse import entity
from warehouse import observations as obs

OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "/tmp/dev-output"))
BATCH = 200
CURATED = (
    "DEMO_PJAN DEMO_R_PJANAGGR3 DEMO_GIND TRNG_LFSE_01 ILC_PEPS01N ISOC_SK_DSKL_I21 IRT_LT_MCBY_M NAMA_10R_2GDP "
    "GOV_10DD_EDPT1 ENV_AIR_GGE RD_E_GERDTOT DEMO_MLEXPEC DEMO_R_MLIFEXP LFSI_NEET_A TIPSII10 DEMO_PJANIND "
    "DEMO_R_PJANIND2 CEI_WM011 ERT_EFF_IC_M EDAT_LFSE_03 DEMO_FIND DEMO_R_FIND2 NAMA_10_GDP NAMA_10_PC UNE_RT_A "
    "UNE_RT_M PRC_HICP_MINR LFSI_EMP_A EI_BSIN_M_R2 EI_BSIN_Q_R2 EI_BSCO_M EI_BSSI_M_R2 STS_INPR_M STS_COPR_M "
    "STS_INPP_M STS_TRTU_M BOP_GDP6_Q BOP_C6_Q BOP_FDI6_FLOW NAMQ_10_GDP NAMQ_10_LP_ULC JVS_Q_NACE2 LFSI_EMP_Q "
    "UNE_RT_Q LFST_R_LFU3RT UNE_LTU_A EARN_GR_GPGR2 NAMA_10_AN6 NAMA_10_A10 ILC_DI12 NAMA_10R_2GVAGR GOV_10A_EXP "
    "EARN_MW_CUR ERT_BIL_EUR_M"
).split()


def note(title: str, data) -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice title={title}::{message}", flush=True)
    else:
        print(f"[notice] {title}: {message}", flush=True)


def main() -> None:
    started = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    cat = catalog()
    con = duckdb.connect()
    con.execute("SET memory_limit = '10GB'; SET preserve_insertion_order = false; SET threads = 8")
    codes = cat.load_table(("silver", "eurostat_codes")).scan(
        row_filter=EqualTo("codelist_id", "GEO"), selected_fields=("code", "name_en")
    ).to_arrow()
    con.register("codes_all", codes)
    con.execute(
        "create table codes as select code, list(distinct name_en order by name_en) as names from codes_all "
        "where code like 'PL%' group by code"
    )
    gmap = cat.load_table(("gold", "map_geography")).scan(
        row_filter=EqualTo("source_system", "eurostat"), selected_fields=("source_code", "geography_key")
    ).to_arrow()
    con.register("gmap", gmap)
    geo = cat.load_table(("gold", "dim_geography")).scan(
        selected_fields=("geography_key", "name_pl", "level_name", "parent_key", "bdl_unit_id", "nuts_code")
    ).to_arrow()
    con.register("geo", geo)
    con.execute(
        "create table pl as select c.code, c.names, coalesce(m.geography_key, '(not in map)') as key "
        "from codes as c left join gmap as m on m.source_code = c.code"
    )
    # where the codes occur: the per-block Gold table if it holds blocks
    gold_geo = None
    try:
        gold_geo = cat.load_table(("gold", "eurostat_geography")).scan(
            selected_fields=("block_id", "geography_source_code", "geography_key", "points")
        ).to_arrow()
        con.register("gold_geo", gold_geo)
        con.execute("create table gg as select * from gold_geo where geography_source_code like 'PL%'")
    except Exception as exc:  # noqa: BLE001 - the table may not exist yet
        note("nuts trial 0 gold.eurostat_geography not read", {"error": f"{type(exc).__name__}: {exc}"[:400]})
    # Silver: the geo_code column of every Eurostat file, PL codes only
    blocks = obs.silver_blocks(cat, "eurostat")
    block_of = {p.split("://", 1)[-1]: b for b, item in blocks.items() for p in item["paths"]}
    paths = sorted(block_of)
    entity._remote(con)
    con.execute("create table s (block varchar, code varchar, n bigint)")
    failed = 0
    for i in range(0, len(paths), BATCH):
        batch = ["s3://" + p if not p.startswith("s3://") else p for p in paths[i : i + BATCH]]
        files = ", ".join("'" + p.replace("'", "''") + "'" for p in batch)
        try:
            rows = con.execute(
                f"select filename, geo_code, count(*) from read_parquet([{files}], filename = true, union_by_name = true) "
                "where geo_code like 'PL%' group by all"
            ).fetchall()
        except duckdb.Error:  # a batch whose files hold no geo_code: read them one by one
            rows = []
            for one in batch:
                try:
                    rows += con.execute(
                        f"select filename, geo_code, count(*) from read_parquet(['{one}'], filename = true) "
                        "where geo_code like 'PL%' group by all"
                    ).fetchall()
                except duckdb.Error:
                    failed += 1
        con.executemany(
            "insert into s values (?, ?, ?)", [(block_of[f.split("://", 1)[-1]], c, n) for f, c, n in rows]
        )
    read_minutes = round((time.monotonic() - started) / 60, 1)
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    con.execute(
        "create table occ as select code, count(distinct block) as blocks, sum(n) as rows, "
        "list(distinct block order by block)[1:4] as sample from s group by code"
    )
    con.execute(
        "create table full_list as select p.code, p.names, p.key, o.blocks, o.rows, o.sample from pl as p "
        "full join occ as o using (code) order by code"
    )
    con.execute(f"copy full_list to '{OUT / 'nuts_pl_codes.json'}' (format json)")
    note(
        "nuts trial 1 totals (codes in list, mapped, unmatched, not in map, in Silver, Silver files, failed files)",
        {
            "totals": q(
                "select count(*) filter (where names is not null), count(*) filter (where key not in ('_X', '(not in map)')), "
                "count(*) filter (where key = '_X'), count(*) filter (where key = '(not in map)'), "
                "count(*) filter (where rows is not null) from full_list"
            )[0],
            "silver_files": len(paths),
            "failed_files": failed,
            "silver_blocks_with_pl": q("select count(distinct block) from s")[0][0],
            "read_minutes": read_minutes,
            "by_length_and_key": q(
                "select length(code), case when key like 'BDL:%' then 'BDL' when key like 'TERC:%' then 'TERC' "
                "when key like 'NUTS:%' then 'NUTS' else key end, count(*), sum(coalesce(rows, 0)) from full_list "
                "group by all order by 1, 2"
            ),
        },
    )
    unmatched = q(
        "select code, [regexp_replace(n, '^(.{40}).*$', '\\1') for n in coalesce(names, [])], coalesce(rows, 0), "
        "coalesce(blocks, 0) from full_list where key not like 'BDL:%' and key not like 'TERC:%' and key not like 'NUTS:%' "
        "order by code"
    )
    for k in range(0, min(len(unmatched), 240), 60):
        note(f"nuts trial {2 + k // 60} unmatched codes {k + 1}-{min(k + 60, len(unmatched))} of {len(unmatched)} (code, names, Silver rows, blocks)", unmatched[k : k + 60])
    note(
        "nuts trial 6 mapped PL codes (code, key, first name, Silver rows)",
        q(
            "select code, key, regexp_replace(names[1], '^(.{24}).*$', '\\1'), coalesce(rows, 0) from full_list "
            "where key like 'BDL:%' or key like 'TERC:%' or key like 'NUTS:%' order by code"
        ),
    )
    note(
        "nuts trial 7 podregions of dim_geography (key, name, parent, nuts_code) and how many PL codes map to each",
        {
            "podregions": q("select count(*), count(nuts_code) from geo where level_name = 'podregion'")[0],
            "codes_per_podregion": q(
                "select n, count(*) from (select g.geography_key, count(f.code) as n from geo as g left join full_list as f "
                "on f.key = g.geography_key where g.level_name = 'podregion' group by 1) group by 1 order by 1"
            ),
            "podregions_without_code": q(
                "select g.geography_key, g.name_pl from geo as g where g.level_name = 'podregion' and g.geography_key "
                "not in (select key from full_list) order by 1"
            ),
        },
    )
    curated = ", ".join(f"'{c}'" for c in CURATED)
    note(
        "nuts trial 8 curated blocks holding PL codes that are unmatched today (block, code, Silver rows)",
        q(
            f"select s.block, s.code, s.n from s join full_list as f using (code) where upper(s.block) in ({curated}) "
            "and f.key not like 'BDL:%' and f.key not like 'TERC:%' and f.key not like 'NUTS:%' order by 1, 2"
        ),
    )
    if gold_geo is not None:
        note(
            "nuts trial 9 gold.eurostat_geography PL codes (blocks, codes, by key kind, points)",
            q(
                "select case when geography_key like 'BDL:%' then 'BDL' when geography_key like 'TERC:%' then 'TERC' "
                "when geography_key like 'NUTS:%' then 'NUTS' else geography_key end, count(distinct block_id), "
                "count(distinct geography_source_code), sum(points) from gg group by 1 order by 1"
            ),
        )
    note("nuts trial end", {"minutes": round((time.monotonic() - started) / 60, 1)})


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        note("nuts trial failed", {"error": f"{type(exc).__name__}: {exc}"[:1500], "trace": traceback.format_exc()[-2000:]})
        raise
