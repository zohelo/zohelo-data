"""Dev probe (read-only): GUS DBW projection blocks in Silver and in production per-block Gold (gold lane, #1185).

Reads the id_zmienna / id_przekroj labels of every dictionary file (bronze.dbw_dictionary_items), five columns of
every Silver file (silver.dbw_observations), and production gold.gus_dbw_measures / gus_dbw_observations. Annotates:
blocks whose name says projection ("prognoz"), their Silver rows and years, rows with a year after the year of the
file's version, flag 30 "Prognoza", and the status those rows hold in Gold today. Writes nothing. At most 10
annotations. Deleted before merge.

python -m dev.dbw_forecast_probe
"""

from __future__ import annotations

import json
import os
import time

import duckdb
from pyiceberg.expressions import In

from ingestion.common.r2 import catalog, req
from warehouse import observations as obs

CHUNK = 300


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
    con.execute(
        "create macro blk(e) as regexp_replace(regexp_replace(e, '^([0-9]+_[0-9]+_[0-9]+)_[0-9]{4}(_[0-9]{1,3})_pl$', "
        "'\\1\\2_pl'), '(_[0-9]{4})?_pl$', '')"
    )
    con.execute("create table d (block_id varchar, entity_id varchar, col varchar, element_id varchar, label varchar)")
    for i in range(0, len(dict_paths), CHUNK):
        con.execute(
            f"insert into d select distinct blk(entity_id), entity_id, lower(nazwa_kolumny), id_elementu, opis "
            f"from {files(dict_paths[i : i + CHUNK])} "
            "where lower(nazwa_kolumny) in ('id_zmienna', 'id_przekroj', 'id_sposob_prezentacji_miara')"
        )
    con.execute(
        "create table s (block_id varchar, year integer, vyear varchar, flag_id bigint, n bigint, sv varchar)"
    )
    for i in range(0, len(silver_paths), CHUNK):
        con.execute(
            f"insert into s select blk(entity_id), year, substr(source_version, 1, 4), flag_id, count(*), "
            f"any_value(source_version) from {files(silver_paths[i : i + CHUNK])} "
            "where value is not null group by all"
        )
    read_s = round(time.monotonic() - started)
    # block name as the build names it: indicator — cross-section (newest wording)
    con.execute(
        "create table names as select block_id, "
        "arg_max(label, entity_id) filter (where col = 'id_zmienna') as indicator, "
        "arg_max(label, entity_id) filter (where col = 'id_przekroj') as section, "
        "string_agg(distinct label, ' | ') filter (where col = 'id_sposob_prezentacji_miara') as presentations "
        "from d group by block_id"
    )
    con.execute(
        "create table nm as select *, lower(coalesce(indicator, '') || ' — ' || coalesce(section, '')) as lname "
        "from names"
    )
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    note(
        "dbw forecast 1 summary",
        {
            "blocks": len(blocks),
            "silver_files": len(silver_paths),
            "dict_files": len(dict_paths),
            "silver_rows_with_value": q("select sum(n) from s")[0][0],
            "version_samples": q("select vyear, count(distinct block_id), sum(n), any_value(sv) from s group by 1 order by 1"),
            "blocks_named_prognoz": q("select count(*) from nm where lname like '%prognoz%'"),
            "blocks_named_other_words": q(
                "select w, count(*) from (select unnest(['projekcj','przewid','szacun','scenariusz','prognoz']) as w) "
                "cross join nm where lname like '%' || w || '%' group by w"
            ),
            "presentations_prognoz": q("select count(*) from nm where lower(presentations) like '%prognoz%'"),
            "read_s": read_s,
        },
    )
    note(
        "dbw forecast 2 blocks named prognoz (block, name, rows, min year, max year, version years, flag30 rows)",
        q(
            "select s.block_id, left(nm.indicator || ' — ' || nm.section, 90), sum(n), min(year), max(year), "
            "string_agg(distinct vyear, ','), sum(n) filter (where flag_id = 30) from s join nm using (block_id) "
            "where nm.lname like '%prognoz%' group by 1, 2 order by 3 desc limit 40"
        ),
    )
    note(
        "dbw forecast 3 rows with year > version year, blocks not named prognoz (block, name, rows, years, vyear, flag30)",
        {
            "total": q(
                "select count(distinct block_id), sum(n) from s left join nm using (block_id) "
                "where try_cast(vyear as integer) < year and vyear <> '1970' and coalesce(nm.lname, '') not like '%prognoz%'"
            ),
            "top": q(
                "select s.block_id, left(coalesce(nm.indicator, '') || ' — ' || coalesce(nm.section, ''), 80), sum(n), "
                "min(year), max(year), string_agg(distinct vyear, ','), sum(n) filter (where flag_id = 30) "
                "from s left join nm using (block_id) where try_cast(vyear as integer) < year and vyear <> '1970' "
                "and coalesce(nm.lname, '') not like '%prognoz%' group by 1, 2 order by 3 desc limit 25"
            ),
        },
    )
    note(
        "dbw forecast 4 flag 30 rows outside prognoz blocks (block, name, rows, years, vyear)",
        {
            "total_flag30": q("select count(distinct block_id), sum(n) from s where flag_id = 30"),
            "outside": q(
                "select s.block_id, left(coalesce(nm.indicator, '') || ' — ' || coalesce(nm.section, ''), 80), sum(n), "
                "min(year), max(year), string_agg(distinct vyear, ',') from s left join nm using (block_id) "
                "where flag_id = 30 and coalesce(nm.lname, '') not like '%prognoz%' group by 1, 2 order by 3 desc limit 25"
            ),
        },
    )
    # production per-block Gold
    try:
        meas = cat.load_table(("gold", "gus_dbw_measures")).scan(
            selected_fields=("block_id", "block_name", "measure_key", "first_date", "last_date", "points", "source_version")
        ).to_arrow()
        con.register("meas_a", meas)
        con.execute("create table meas as select * from meas_a")
        fb = [r[0] for r in con.execute("select distinct block_id from meas where lower(block_name) like '%prognoz%'").fetchall()]
        stat = []
        if fb:
            ob = cat.load_table(("gold", "gus_dbw_observations")).scan(
                row_filter=In("block_id", fb), selected_fields=("block_id", "observation_status_key", "date_key")
            ).to_arrow()
            con.register("ob_a", ob)
            stat = q("select observation_status_key, count(distinct block_id), count(*), min(date_key), max(date_key) from ob_a group by 1")
        note(
            "dbw forecast 5 production gold",
            {
                "blocks_in_gold": q("select count(distinct block_id), sum(points) from meas")[0],
                "prognoz_blocks_in_gold": q(
                    "select count(distinct block_id), count(*), sum(points) from meas where lower(block_name) like '%prognoz%'"
                )[0],
                "status_of_prognoz_rows": stat,
                "measures_last_date_after_version": q(
                    "select count(distinct block_id), count(*), sum(points) from meas "
                    "where year(last_date) > try_cast(substr(source_version, 1, 4) as integer) "
                    "and lower(block_name) not like '%prognoz%'"
                )[0],
                "samples": q(
                    "select block_id, left(block_name, 70), measure_key, first_date, last_date, points, source_version "
                    "from meas where lower(block_name) like '%prognoz%' order by points desc limit 8"
                ),
            },
        )
    except Exception as exc:  # report, do not hide
        note("dbw forecast 5 production gold failed", repr(exc)[:2000])
    note("dbw forecast 6 done", {"seconds": round(time.monotonic() - started)})


if __name__ == "__main__":
    main()
