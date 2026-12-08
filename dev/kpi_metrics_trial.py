"""Dev trial (read-only, gold lane, #3602): the rows that the draft metrics models of nine KPIs would hold, computed
from production Gold exactly as macros/poc_metrics.sql does (activated measures matching the kpi_measure patterns of
this branch, total series only, `_X` areas left out). Per KPI x source: rows, series, areas, dates, duplicates by
series_key x date_key, value range per measure and unit, Poland's latest values. Writes nothing. Deleted before merge.

python -m dev.kpi_metrics_trial
"""

from __future__ import annotations

import json
import os

import duckdb
from pyiceberg.expressions import In

from ingestion.common.r2 import catalog

# kpi_key, source_system, measure_key_pattern (this branch's kpi_measure rows of the nine KPIs; the Y_LT25 row removed)
PATTERNS = [
    ("population_usual_residence", "eurostat", "eurostat:DEMO_PJAN:NR"),
    ("population_usual_residence", "eurostat", "eurostat:DEMO_R_PJANAGGR3:NR"),
    ("unemployment_rate_monthly_sa", "eurostat", "eurostat:UNE_RT_M:PC_ACT:TOTAL"),
    ("unemployment_rate_monthly_sa", "world_bank_gem", "world_bank_gem:UNEMPSA_:pct"),
    ("unemployment_rate_monthly_sa", "unece", "unece:55_en_MEUnRateM_r:percent:c0000863"),
    ("employment_rate_15plus", "world_bank_wdi", "world_bank_wdi:SL.EMP.TOTL.SP.ZS"),
    ("net_migration", "eurostat", "eurostat:DEMO_GIND:%:CNMIGRAT"),
    ("net_migration", "world_bank_wdi", "world_bank_wdi:SM.POP.NETM"),
    ("live_births", "eurostat", "eurostat:DEMO_GIND:%:LBIRTH"),
    ("live_births", "gus_bdl", "gus_bdl:P1873:-:Urodzenia żywe"),
    ("deaths", "eurostat", "eurostat:DEMO_GIND:%:DEATH"),
    ("dwellings_completed", "gus_bdl", "gus_bdl:P3824:-:mieszkania"),
    ("population_density", "gus_bdl", "gus_bdl:P2425:osoba:ludność na 1 km2"),
    ("gold_price", "nbp", "nbp:gold:price"),
    ("unemployment_rate_monthly_sa", "eurostat", "eurostat:UNE_RT_M:PC_ACT:Y_LT25"),  # the removed row, reported apart
]
FACTS = ["gold.fact_annual", "gold.fact_semiannual", "gold.fact_quarterly", "gold.fact_monthly", "gold.fact_daily"]


def note(title: str, data) -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice title={title}::{message}", flush=True)
    else:
        print(f"[notice] {title}: {message}", flush=True)


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    con.execute("create table p (kpi_key varchar, source_system varchar, pattern varchar)")
    con.executemany("insert into p values (?, ?, ?)", PATTERNS)
    dm = cat.load_table("gold.dim_measure").scan(
        selected_fields=("measure_key", "source_system", "unit_key", "activated", "measure_name")
    ).to_arrow()
    con.register("dm_all", dm)
    con.execute(
        "create table members as select p.kpi_key, p.pattern, d.measure_key, d.source_system, d.unit_key, d.activated "
        "from p join dm_all d on d.source_system = p.source_system and d.measure_key like p.pattern"
    )
    note(
        "kpi 1 measures per pattern (kpi, source, pattern, measure, unit, activated)",
        q("select kpi_key, source_system, pattern, measure_key, unit_key, activated from members order by 1, 2, 4"),
    )
    keys = [r[0] for r in q("select distinct measure_key from members where activated")]
    parts = []
    for name in FACTS:
        try:
            t = cat.load_table(name)
        except Exception as exc:  # noqa: BLE001
            note("kpi fact table missing", f"{name}: {type(exc).__name__}")
            continue
        a = t.scan(
            row_filter=In("measure_key", keys),
            selected_fields=("series_key", "measure_key", "geography_key", "date_key", "frequency", "value",
                             "observation_status_key", "source_system"),
        ).to_arrow()
        tbl = name.split(".")[1]
        con.register(tbl, a)
        parts.append(f"select * from {tbl}")
    con.execute("create table f as " + " union all ".join(parts))
    ser = cat.load_table("gold.dim_series").scan(
        row_filter=In("measure_key", keys), selected_fields=("series_key", "is_total", "breakdown_json")
    ).to_arrow()
    con.register("s", ser)
    geo = cat.load_table("gold.dim_geography").scan(selected_fields=("geography_key", "level_name")).to_arrow()
    con.register("g", geo)
    con.execute(
        "create table m as select mb.kpi_key, mb.pattern, f.*, g.level_name, s.is_total from f "
        "join (select distinct kpi_key, pattern, measure_key from members where activated) mb using (measure_key) "
        "join s using (series_key) left join g using (geography_key)"
    )
    con.execute("create table mt as select * from m where is_total and geography_key <> '_X'")
    note(
        "kpi 2 rows per kpi x source (rows, series, areas, measures, freq, first, last, not-total rows, _X rows)",
        q(
            "select kpi_key, source_system, count(*) filter (where is_total and geography_key <> '_X'), "
            "count(distinct series_key) filter (where is_total and geography_key <> '_X'), "
            "count(distinct geography_key) filter (where is_total and geography_key <> '_X'), "
            "count(distinct measure_key), string_agg(distinct frequency, ''), min(date_key), max(date_key), "
            "count(*) filter (where not is_total), count(*) filter (where geography_key = '_X') "
            "from m group by all order by 1, 2"
        ),
    )
    note(
        "kpi 3 duplicates (series x date; kpi x source x area x date) and statuses",
        {
            "series_x_date": q(
                "select kpi_key, count(*) from (select kpi_key, series_key, date_key from mt group by all "
                "having count(*) > 1) group by 1"
            ),
            "kpi_src_geo_date": q(
                "select kpi_key, source_system, count(*) from (select kpi_key, source_system, geography_key, date_key "
                "from mt group by all having count(*) > 1) group by all order by 1, 2"
            ),
            "status": q("select kpi_key, observation_status_key, count(*) from mt group by all order by 1, 2"),
        },
    )
    note(
        "kpi 4 value range per measure (kpi, measure, rows, min, max, zeros, argmax area, argmax date)",
        q(
            "select kpi_key, measure_key, count(*), min(value), max(value), count(*) filter (where value = 0), "
            "arg_max(geography_key, value), arg_max(date_key, value) from mt group by all order by 1, 2"
        ),
    )
    note(
        "kpi 5 rows by geography level (kpi, source, level, rows)",
        q("select kpi_key, source_system, level_name, count(*) from mt group by all order by 1, 2, 3"),
    )
    note(
        "kpi 6 Poland latest per measure (kpi, measure, date, value)",
        q(
            "select kpi_key, measure_key, max(date_key), arg_max(value, date_key) from mt where geography_key = 'PL' "
            "group by all order by 1, 2"
        ),
    )
    note(
        "kpi 7 Poland spot 2023 (kpi, measure, date, value)",
        q(
            "select kpi_key, measure_key, date_key, value from mt where geography_key = 'PL' "
            "and date_key = date '2023-01-01' order by 1, 2"
        ),
    )


if __name__ == "__main__":
    main()
