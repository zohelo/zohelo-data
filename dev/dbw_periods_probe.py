"""Dev probe (read-only): every GUS DBW period label (`id_okres`) and how much Silver each holds (gold lane, #2873
gold queue item 1, open decision 5 of docs/gold-coverage.md).

Reads the id_okres and id_daty rows of every dictionary file (bronze.dbw_dictionary_items) and four columns of every
Silver file (silver.dbw_observations: entity_id, period_id, year, value), classifies each period with the current
rule (warehouse/entity/gold_gus_dbw_periods.sql) and annotates: id stability, the label structure, every label the
rule does not place with its rows, the blocks that hold only such periods, and id_daty labels next to non-calendar
years. Writes nothing. At most 10 annotations. Deleted before merge.

python -m dev.dbw_periods_probe
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
import traceback

import duckdb

from ingestion.common.r2 import catalog, req
from ingestion.common.report import annotate
from warehouse import observations as obs

CHUNK = 400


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
    """As ingestion.common.report.annotate, without escaping Polish letters (they took 6 characters each)."""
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
    con.execute("create table d (entity_id varchar, column_name varchar, element_id varchar, label varchar)")
    for i in range(0, len(dict_paths), CHUNK):
        con.execute(
            f"insert into d select entity_id, lower(nazwa_kolumny), id_elementu, opis from {files(dict_paths[i : i + CHUNK])} "
            "where lower(nazwa_kolumny) in ('id_okres', 'id_daty')"
        )
    con.execute("create table s (entity_id varchar, period_id integer, year integer, n bigint, nv bigint)")
    for i in range(0, len(silver_paths), CHUNK):
        con.execute(
            f"insert into s select entity_id, period_id, year, count(*), count(value) from {files(silver_paths[i : i + CHUNK])} "
            "group by all"
        )
    read_s = round(time.monotonic() - started)
    con.execute(
        "create macro blk(e) as regexp_replace(regexp_replace(e, '^([0-9]+_[0-9]+_[0-9]+)_[0-9]{4}(_[0-9]{1,3})_pl$', "
        "'\\1\\2_pl'), '(_[0-9]{4})?_pl$', '')"
    )
    # the current rule, applied to every distinct period label
    con.execute(
        "create table labels as select distinct 'id_okres' as column_name, element_id, label from d "
        "where column_name = 'id_okres'"
    )
    rule = Path("warehouse/entity/gold_gus_dbw_periods.sql").read_text()
    con.execute(f"create table pe as {rule}")
    con.execute(
        "create table sl as select s.*, blk(s.entity_id) as block_id, d.label, "
        "lower(trim(string_split(d.label, ' - ')[1])) as cycle, lower(trim(string_split(d.label, ' - ')[2])) as kind, "
        "lower(trim(array_to_string(string_split(d.label, ' - ')[3:], ' - '))) as name, "
        "p.frequency as freq "
        "from s left join d on d.entity_id = s.entity_id and d.column_name = 'id_okres' "
        "and d.element_id = cast(s.period_id as varchar) "
        "left join pe as p on p.period_id = s.period_id and p.period_name = d.label"
    )
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    note(
        "dbw periods 1 summary",
        {
            "blocks": len(blocks),
            "silver_files": len(silver_paths),
            "dict_files": len(dict_paths),
            "silver": q(
                "select sum(n), sum(nv), sum(nv) filter (where freq is not null), "
                "sum(nv) filter (where freq is null), sum(nv) filter (where label is null) from sl"
            )[0],
            "period_ids": q(
                "select count(distinct element_id), count(distinct label) from d where column_name='id_okres'"
            )[0],
            "ids_with_2plus_labels": q(
                "select element_id, list(distinct label) from d where column_name='id_okres' group by 1 "
                "having count(distinct label) > 1 limit 8"
            ),
            "labels_with_2plus_ids": q(
                "select label, list(distinct element_id) from d where column_name='id_okres' group by 1 "
                "having count(distinct element_id) > 1 limit 8"
            ),
            "read_s": read_s,
        },
    )
    note(
        "dbw periods 2 structure (cycle|kind: labels, blocks, rows with value, placed rows)",
        q(
            "select cycle || '|' || kind, count(distinct label), count(distinct block_id), sum(nv), "
            "coalesce(sum(nv) filter (where freq is not null), 0) from sl group by 1 order by 4 desc"
        ),
    )
    unplaced = q(
        "select period_id, label, count(distinct block_id), sum(nv), min(year), max(year) from sl "
        "where freq is null group by 1, 2 order by 4 desc"
    )
    rows = [list(r) for r in unplaced]
    for part in range(3):
        chunk = rows[part * 30 : (part + 1) * 30]
        if chunk:
            note(
                f"dbw periods {3 + part} unplaced labels (id, label, blocks, rows with value, years) part {part + 1}",
                chunk,
            )
    note(
        "dbw periods 6 blocks",
        {
            "with_unplaced": q("select count(distinct block_id) from sl where freq is null and nv > 0")[0][0],
            "only_unplaced": q(
                "select count(*), sum(v) from (select block_id, sum(nv) as v from sl group by 1 "
                "having coalesce(sum(nv) filter (where freq is not null), 0) = 0 and sum(nv) > 0)"
            )[0],
            "only_unplaced_kinds": q(
                "select k, count(*) from (select block_id, string_agg(distinct kind, '+' order by kind) as k "
                "from sl where nv > 0 group by 1 having count(*) filter (where freq is not null) = 0) group by 1 "
                "order by 2 desc limit 10"
            ),
            "mix_patterns": q(
                "select k, count(*) from (select block_id, string_agg(distinct cycle || '|' || kind, '+' order by "
                "cycle || '|' || kind) as k from sl where nv > 0 group by 1 having count(*) filter (where freq is null) "
                "> 0) group by 1 order by 2 desc limit 15"
            ),
        },
    )
    note(
        "dbw periods 7 cumulative and other unplaced names (kind, name, cycle, rows with value)",
        q("select kind, name, cycle, sum(nv) from sl where freq is null group by all order by 1, 2 limit 80"),
    )
    note(
        "dbw periods 8 id_daty labels in blocks with unplaced periods (kind, id_daty label, files)",
        q(
            "select sl.kind, d.label, count(distinct sl.entity_id) from sl join d on d.entity_id = sl.entity_id "
            "and d.column_name = 'id_daty' and d.element_id = cast(sl.year as varchar) where sl.freq is null "
            "group by all order by 3 desc limit 40"
        ),
    )
    note(
        "dbw periods 9 id_daty label forms over all files (sample label, files, id = label?)",
        q(
            "select regexp_replace(label, '[0-9]', '9', 'g') as form, any_value(label), count(distinct entity_id), "
            "count(*) filter (where element_id = label) from d where column_name = 'id_daty' group by 1 "
            "order by 3 desc limit 15"
        ),
    )
    note("dbw periods 10 done", {"minutes": round((time.monotonic() - started) / 60, 1)})


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        annotate(
            "error",
            "dbw periods probe failed",
            {"error": f"{type(exc).__name__}: {exc}"[:1500], "trace": traceback.format_exc()[-1500:]},
        )
        raise
