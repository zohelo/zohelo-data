"""Dev probe (read-only, gold lane): evidence for the open Gold stage issues #1146 Eurostat, #1153 WDI, #1160 PRG and
#1166 NBP ("observations in Gold v1 facts joined to conformed dimensions with no unmatched keys; measures in the
catalogue tables"). Reads production gold.build_check, grain_check, dim_series, dim_geography, dim_measure,
measure_catalog and the per-block tables <source>_measures / _geography. Writes nothing. At most 10 annotations.
Deleted before merge.

python -m dev.gold_stage_probe
"""

from __future__ import annotations

import json
import os
import time

import duckdb

from ingestion.common.r2 import catalog

SOURCES = ("eurostat", "world_bank_wdi", "nbp", "gugik_prg")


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
    con = duckdb.connect()
    loaded = []

    def load(name: str, fields: tuple[str, ...] | None = None) -> bool:
        try:
            t = cat.load_table(("gold", name))
            scan = t.scan(selected_fields=fields) if fields else t.scan()
            con.register(name + "_a", scan.to_arrow())
            con.execute(f"create table {name} as select * from {name}_a")
            loaded.append(name)
            return True
        except Exception as exc:  # report, do not hide
            note(f"stage probe load {name} failed", repr(exc)[:500])
            return False

    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    src = "(" + ", ".join(f"'{s}'" for s in SOURCES) + ")"

    load("build_check")
    load("grain_check")
    load("dim_geography", ("geography_key",))
    load("dim_series", ("series_key", "measure_key", "geography_key", "source_system", "gold_block"))
    load("dim_measure")
    load("measure_catalog", ("measure_key", "source_system"))

    out = {}
    if "build_check" in loaded:
        out["build_check"] = q(
            f"select source_system, count(*) blocks, sum(row_count) rows_, sum(rows_geography_unmatched) unmatched, "
            f"sum(rows_period_unplaced) unplaced, count(*) filter (where row_count = 0) empty_blocks "
            f"from build_check where source_system in {src} group by 1 order by 1"
        )
        out["unmatched_samples"] = q(
            f"select source_system, block_id, rows_geography_unmatched, unmatched_sample from build_check "
            f"where source_system in {src} and rows_geography_unmatched > 0 order by 3 desc limit 15"
        )
        out["empty_blocks"] = q(
            f"select source_system, block_id, note from build_check where source_system in {src} and row_count = 0 limit 15"
        )
    note("stage probe 1 curated build_check", out)

    out = {}
    if "grain_check" in loaded:
        out["grain_dupes"] = q(f"select source_system, count(*) from grain_check group by 1")
    if "dim_series" in loaded and "dim_geography" in loaded:
        out["series_geo_not_in_dim"] = q(
            f"select s.source_system, count(*), (list(distinct s.geography_key))[1:8] from dim_series s "
            f"left join dim_geography g using (geography_key) where s.source_system in {src} "
            f"and g.geography_key is null group by 1"
        )
        out["series_per_source"] = q(
            f"select source_system, count(*), count(distinct measure_key), count(*) filter (where geography_key = '_X') "
            f"from dim_series where source_system in {src} group by 1 order by 1"
        )
    if "dim_measure" in loaded and "dim_series" in loaded:
        out["series_measure_not_in_dim_measure"] = q(
            f"select s.source_system, count(distinct s.measure_key) from dim_series s left join dim_measure m "
            f"using (measure_key) where s.source_system in {src} and m.measure_key is null group by 1"
        )
    if "measure_catalog" in loaded and "dim_measure" in loaded:
        out["dim_measure_vs_catalog"] = q(
            f"select m.source_system, count(*), count(c.measure_key) from dim_measure m left join measure_catalog c "
            f"using (measure_key) where m.source_system in {src} group by 1 order by 1"
        )
    note("stage probe 2 curated facts vs dimensions", out)

    for s in SOURCES:
        res = {}
        okm = load(f"{s}_measures")
        okg = load(f"{s}_geography")
        if okm:
            res["measures"] = q(
                f"select count(distinct block_id), count(*), sum(points), sum(points_geography_unmatched) from {s}_measures"
            )[0]
            if "dim_measure" in loaded:
                res["not_in_dim_measure"] = q(
                    f"select count(*) from {s}_measures m left join dim_measure d using (measure_key) where d.measure_key is null"
                )[0]
            if "measure_catalog" in loaded:
                res["not_in_catalog"] = q(
                    f"select count(*) from {s}_measures m left join measure_catalog d using (measure_key) where d.measure_key is null"
                )[0]
        if okg:
            res["geo_codes"] = q(
                f"select count(*), count(*) filter (where geography_key = '_X'), sum(points) filter (where geography_key = '_X') "
                f"from {s}_geography"
            )[0]
            res["unmatched_codes"] = q(
                f"select geography_source_code, count(distinct block_id), sum(points) from {s}_geography "
                f"where geography_key = '_X' group by 1 order by 3 desc limit 25"
            )
            if "dim_geography" in loaded:
                res["key_not_in_dim"] = q(
                    f"select count(*), (list(distinct x.geography_key))[1:8] from {s}_geography x left join dim_geography g "
                    f"using (geography_key) where g.geography_key is null and x.geography_key not in ('_X', '_Z')"
                )[0]
        note(f"stage probe 3 per-block {s}", res)
        for t in (f"{s}_measures", f"{s}_geography"):
            if t in loaded:
                con.execute(f"drop table {t}")
    note("stage probe 4 done", {"seconds": round(time.monotonic() - started), "loaded": loaded})


if __name__ == "__main__":
    main()
