"""Dev probe (read-only): GUS BDL period labels behind frequency X (gold lane, #2873 gold queue item 4, D45 for BDL).

Reads silver.bdl_variables (every variable's labels n1-n5) through an Iceberg scan and, for every subgroup that has a
variable the current rule (warehouse/entity/gold_gus_bdl_labels.sql) gives frequency X, four columns of its Silver
file (dimension_values, year, value, measure_unit). Annotates: every first label and how the rule reads it, period
words in other label positions, the X labels with variables/subgroups/rows, the subgroups with only X rows (P2552,
P2798 in the first load), the label sets of those subgroups. Writes nothing. At most 10 annotations. Deleted before
merge.

python -m dev.bdl_periods_probe
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
import traceback

import duckdb

from ingestion.common.r2 import catalog, req
from warehouse import observations as obs

PERIODISH = (
    r"(stycz|lut|marz|kwie|maj|czerw|lip|sierp|wrze|październik|listopad|grud|kwarta|półrocz|"
    r"narast|^rok$|^lata |miesi|\b[ivx]+-[ivx]+\b|^[0-9]{1,2}-[0-9]{1,2}|okres)"
)


def note(title: str, data, level: str = "notice") -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}", flush=True)
    else:
        print(f"[{level}] {title}: {message}", flush=True)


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


def main() -> None:
    started = time.monotonic()
    cat = catalog()
    con = connect()
    var = cat.load_table(("silver", "bdl_variables")).scan(
        selected_fields=("subgroup_id", "variable_id", "n1", "n2", "n3", "n4", "n5", "dimension_key", "level",
                         "measure_unit_name")
    ).to_arrow()
    con.register("var_arrow", var)
    con.execute("create table v as select * from var_arrow")
    # the current labels rule, applied to all variables at once (its `silver` relation needs dimension_values)
    rule = Path("warehouse/entity/gold_gus_bdl_labels.sql").read_text(encoding="utf-8")
    con.execute("create table lab (subgroup_id varchar, dimension_values varchar, period_code varchar, frequency varchar)")
    # the measure/breakdown split is per subgroup, but frequency and period_code depend only on the labels:
    # one pass over all distinct label sets suffices for them
    con.execute("create or replace view silver as select dimension_key as dimension_values from v")
    con.execute(
        f"insert into lab select null, dimension_values, period_code, frequency from ({rule})"
    )
    con.execute(
        "create table vx as select v.*, l.period_code, l.frequency from v left join lab as l "
        "on v.dimension_key is not distinct from l.dimension_values"
    )
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    note(
        "bdl periods 1 summary",
        {
            "variables": q("select count(*), count(distinct subgroup_id), count(distinct dimension_key) from v")[0],
            "by_frequency (freq, variables, subgroups)": q(
                "select frequency, count(*), count(distinct subgroup_id) from vx group by 1 order by 2 desc"
            ),
            "subgroups_only_X": q(
                "select list(subgroup_id order by subgroup_id) from (select subgroup_id from vx group by 1 "
                "having bool_and(frequency = 'X'))"
            )[0][0],
            "subgroups_some_X": q("select count(distinct subgroup_id) from vx where frequency = 'X'")[0][0],
            "read_s": round(time.monotonic() - started),
        },
    )
    note(
        "bdl periods 2 X first labels (n1, freq, variables, subgroups, sample subgroups)",
        q(
            "select n1, count(*), count(distinct subgroup_id), list(distinct subgroup_id)[1:6] from vx "
            "where frequency = 'X' group by 1 order by 2 desc limit 60"
        ),
    )
    note(
        "bdl periods 3 period-like n1 not X (n1, freq, variables, subgroups)",
        q(
            f"select n1, frequency, count(*), count(distinct subgroup_id) from vx where frequency <> 'X' "
            f"and regexp_matches(lower(n1), '{PERIODISH}') group by all order by 3 desc limit 80"
        ),
    )
    note(
        "bdl periods 4 period-like words in n2..n5 (pos, label, variables, subgroups, n1 sample)",
        q(
            f"""select pos, lab, count(*), count(distinct subgroup_id), any_value(n1) from (
                  select subgroup_id, n1, unnest([2, 3, 4, 5]) as pos, unnest([n2, n3, n4, n5]) as lab from v)
                where lab is not null and regexp_matches(lower(lab), '{PERIODISH}')
                group by all order by 3 desc limit 60"""
        ),
    )
    # Silver rows of subgroups with X variables
    sx = [r[0] for r in q("select distinct subgroup_id from vx where frequency = 'X' order by 1")]
    blocks = obs.silver_blocks(cat, "gus_bdl")
    paths = sorted({p for b in sx if b in blocks for p in blocks[b]["paths"]})
    con.execute(
        "create table s (subgroup_id varchar, dimension_values varchar, measure_unit varchar, y_min integer, "
        "y_max integer, n bigint, nv bigint)"
    )
    for i in range(0, len(paths), 200):
        con.execute(
            f"insert into s select subgroup_id, dimension_values, any_value(measure_unit), min(year), max(year), "
            f"count(*), count(value) from {files(paths[i : i + 200])} group by 1, 2"
        )
    con.execute(
        "create table sl as select s.*, l.frequency, l.period_code from s left join lab as l "
        "on s.dimension_values is not distinct from l.dimension_values"
    )
    note(
        "bdl periods 5 silver of subgroups with X",
        {
            "subgroups_with_X": len(sx),
            "in_silver": sum(1 for b in sx if b in blocks),
            "files": len(paths),
            "rows_by_freq (freq, label sets, rows, rows with value)": q(
                "select frequency, count(*), sum(n), sum(nv) from sl group by 1 order by 3 desc"
            ),
            "silver_label_sets_not_in_variables": q("select count(*), sum(nv) from sl where frequency is null")[0],
        },
    )
    note(
        "bdl periods 6 X period labels in silver (period_code, subgroups, label sets, rows with value, years)",
        q(
            "select period_code, count(distinct subgroup_id), count(*), sum(nv), min(y_min), max(y_max) from sl "
            "where frequency = 'X' group by 1 order by 4 desc limit 60"
        ),
    )
    note(
        "bdl periods 7 subgroups by X share (subgroup, rows with value X, rows with value other, X labels)",
        q(
            "select subgroup_id, coalesce(sum(nv) filter (where frequency = 'X'), 0), "
            "coalesce(sum(nv) filter (where frequency <> 'X'), 0), "
            "list(distinct period_code) filter (where frequency = 'X') from sl group by 1 order by 2 desc limit 40"
        ),
    )
    for sub in ("P2552", "P2798"):
        note(
            f"bdl periods 8 {sub} label sets (labels, unit, rows, with value, years)",
            q(
                f"select dimension_values, measure_unit, n, nv, y_min, y_max from sl where subgroup_id = '{sub}' "
                "order by dimension_values limit 40"
            ),
        )
    note(
        "bdl periods 10 mixed subgroups: which plain labels sit beside X (subgroup, plain period codes, X codes)",
        {
            "pairs": q(
                "select subgroup_id, list(distinct coalesce(period_code, '(none)')) filter (where frequency <> 'X'), "
                "list(distinct period_code) filter (where frequency = 'X') from sl group by 1 "
                "having count(*) filter (where frequency <> 'X') > 0 order by 1 limit 40"
            ),
            "minutes": round((time.monotonic() - started) / 60, 1),
        },
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        note("bdl periods probe failed", {"traceback": traceback.format_exc()[-3000:]}, "error")
        raise
