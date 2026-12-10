"""Read-only Dev probe for Gold redesign P4 PR 2b (#3670): the measures still without a subject area.

Applies this branch's warehouse/seed_rows/indicator_subject rules (longest pattern of the measure's source) to the
activated curated measures of production gold.dim_measure and to every per-block measure (gold.<source>_measures),
and prints tagged lines to the job log (nothing is written to R2):
  @@COV|feed|source|measures|assigned                   coverage per source
  @@UCUR|source|block|measure_key|kpi_keys|name         curated measures without a subject
  @@UBLK|source|block|measure_key|codes|name|block_name per-block measures without a subject
  @@STR|indicator.dimension|unit|name_pl|name_en|objective_pl   gus_strateg SOR indicators (silver)
  @@SDG|series|goals|targets|indicators|description     un_sdg series of the unassigned measures (silver)
  @@KPIX|kpi|subgroup subject|measure|measure subject   a KPI measure whose subject differs from its KPI's subgroup
  @@TIE|feed|source|measure_key|patterns                pattern ties
Deleted before the merge.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ingestion.common.report import annotate  # noqa: E402
from ops import gold_keys  # noqa: E402
from warehouse import observations  # noqa: E402

ROWS = ROOT / "warehouse" / "seed_rows"
SEEDS = ROOT / "warehouse" / "seeds"


def out(tag: str, *values) -> None:
    print("@@" + tag + "|" + "|".join("" if v is None else str(v).replace("|", "/").replace("\n", " ") for v in values))


def main() -> int:
    import duckdb

    notes: dict = {}
    local = duckdb.connect()
    csv = "header = true, all_varchar = true, union_by_name = true, delim = ',', quote = '\"', escape = '\"'"
    local.execute(f"create table subj as select * from read_csv('{ROWS}/indicator_subject/*.csv', {csv})")
    local.execute(f"create table dom as select * from read_csv('{SEEDS}/domain.csv', {csv})")
    local.execute(f"create table kpi as select * from read_csv('{ROWS}/kpi/*.csv', {csv})")
    notes["indicator_subject rows"] = local.execute("select count(*) from subj").fetchone()[0]
    con = gold_keys.connect()
    try:
        cur = con.execute(
            "select 'curated' as feed, source_system, block_id, measure_key, kpi_keys, measure_name, "
            "cast(null as varchar) as codes, cast(null as varchar) as block_name, series "
            "from r2.gold.dim_measure where activated"
        ).to_arrow_table()
        local.register("cur_a", cur)
        local.execute("create table m as select * from cur_a")
        errors = {}
        for source in sorted(observations.SOURCES):
            table = observations.table_ids(source)["measures"][1]
            try:
                arrow = con.execute(
                    "select 'per_block' as feed, source_system, block_id, measure_key, "
                    "cast(null as varchar) as kpi_keys, measure_name, "
                    f"measure_codes as codes, block_name, series from r2.gold.{table}"
                ).to_arrow_table()
            except Exception as exc:
                errors[source] = f"{type(exc).__name__}: {str(exc)[:200]}"
                continue
            local.register("one", arrow)
            local.execute("insert into m select * from one")
            local.unregister("one")
        notes["per-block tables not read"] = errors
        local.execute(
            """create table matched as
               select m.feed, m.source_system, m.measure_key, s.domain_key,
                      length(coalesce(s.measure_key_pattern, '')) as l, coalesce(s.measure_key_pattern, '') as p
               from m join subj as s
                 on m.source_system = s.source_system
                and m.measure_key like coalesce(nullif(s.measure_key_pattern, ''), '%')"""
        )
        for r in local.execute(
            """with lo as (select *, max(l) over (partition by feed, source_system, measure_key) as mx from matched)
               select feed, source_system, measure_key, list(p || ' -> ' || domain_key order by p) from lo
               where l = mx group by 1, 2, 3 having count(*) > 1 order by 1, 2, 3"""
        ).fetchall():
            out("TIE", *r)
        local.execute(
            """create table assigned as
               select m.*, coalesce(d.subject_area, '_U') as subject_area
               from m
               left join (select feed, source_system, measure_key, arg_max(domain_key, l) as domain_key
                          from matched group by 1, 2, 3) as x using (feed, source_system, measure_key)
               left join dom as d on x.domain_key = d.domain_key"""
        )
        for r in local.execute(
            "select feed, source_system, count(*), count(*) filter (where subject_area <> '_U') from assigned "
            "group by 1, 2 order by 1, 2"
        ).fetchall():
            out("COV", *r)
        notes["unassigned (feed, source, measures)"] = local.execute(
            "select feed, source_system, count(*) from assigned where subject_area = '_U' group by 1, 2 order by 1, 2"
        ).fetchall()
        for r in local.execute(
            "select source_system, block_id, measure_key, kpi_keys, measure_name from assigned "
            "where feed = 'curated' and subject_area = '_U' order by 1, 3"
        ).fetchall():
            out("UCUR", *r)
        for r in local.execute(
            "select source_system, block_id, measure_key, codes, measure_name, block_name from assigned "
            "where feed = 'per_block' and subject_area = '_U' order by 1, 2, 3"
        ).fetchall():
            out("UBLK", *r)
        for r in local.execute(
            """with km as (
                   select unnest(string_split(trim(a.kpi_keys, '|'), '|')) as kpi_key, a.measure_key, a.subject_area
                   from assigned as a where a.feed = 'curated' and a.kpi_keys is not null)
               select km.kpi_key, d.subject_area, km.measure_key, km.subject_area
               from km join kpi as k using (kpi_key) left join dom as d on k.subgroup_key = d.domain_key
               where km.subject_area <> '_U' and km.subject_area is distinct from d.subject_area order by 1, 3"""
        ).fetchall():
            out("KPIX", *r)
        try:
            for r in con.execute(
                "select indicator_id || '.' || dimension_id, unit_code, indicator_name_pl, indicator_name_en, "
                "objective_pl from r2.silver.gus_strateg_indicators order by indicator_id, dimension_id"
            ).fetchall():
                out("STR", *r)
        except Exception as exc:
            traceback.print_exc()
            notes["strateg"] = f"error {exc}"
        try:
            wanted = [
                r[0].rsplit(":", 1)[-1]
                for r in local.execute(
                    "select measure_key from assigned where source_system = 'un_sdg' and subject_area = '_U'"
                ).fetchall()
            ]
            local.execute("create table w (series varchar)")
            local.executemany("insert into w values (?)", [[w] for w in wanted])
            found = con.execute(
                "select series_code, string_agg(distinct goals, ';'), string_agg(distinct targets, ';'), "
                "string_agg(distinct indicators, ';'), any_value(series_description) "
                "from r2.silver.un_sdg_observations group by 1"
            ).fetchall()
            keep = set(wanted)
            for r in found:
                if r[0] in keep:
                    out("SDG", *r)
        except Exception as exc:
            traceback.print_exc()
            notes["sdg"] = f"error {exc}"
    finally:
        con.close()
    annotate("notice", "p4b probe", notes)
    print(json.dumps(notes, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
