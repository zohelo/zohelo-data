"""Dev trial (gold lane): per-block Gold for gdelt (CD-030) and wikimedia_pageviews (CD-025). Read-only against
production: Bronze bronze.gdelt_timeline and bronze.wiki_pageviews are read; the branch's Silver SQL (gdelt_daily,
wiki_article_views, and the refactored topic_volume / topic_attention compared with main's SQL on the same Bronze),
its yml tests and the singular tests run in DuckDB; Silver is written to scratch Iceberg tables in zz_dev_topic_gold
and put through warehouse/observations.py (--trial). Grain by series_key x date_key, spot values for Poland. Counts
and aggregates only. Everything written is removed at the end. Never merged."""

from __future__ import annotations

import io
import os
from pathlib import Path
import re
import sys

import duckdb
import jinja2
import yaml

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate

ROOT = Path(__file__).resolve().parents[1]
DEV = Path(__file__).resolve().parent
SCRATCH = "zz_dev_topic_gold"


def render(text: str, tables: dict[str, str]) -> str:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", text, flags=re.S)
    return jinja2.Environment().from_string(text).render(
        source=lambda s, t: tables[t], ref=lambda m: tables[m]
    )


def model(path: str, tables: dict[str, str]) -> str:
    return render((ROOT / path).read_text(), tables)


def yml_tests(con, n, path: Path, topics: str) -> dict[str, int]:
    failures = {}
    for m in yaml.safe_load(path.read_text())["models"]:
        name = m["name"]
        for test in m.get("tests", []):
            if "unique" in test:
                expr = test["unique"]["column_name"]
                failures[f"{name} unique"] = n(
                    f"select count(*) from (select 1 from {name} group by {expr} having count(*) > 1)")
        for column in m.get("columns", []):
            for test in column.get("tests", []):
                c = column["name"]
                if test == "not_null":
                    failures[f"{name} not_null {c}"] = n(f"select count(*) from {name} where {c} is null")
                elif isinstance(test, dict) and "accepted_values" in test:
                    values = [str(v) for v in test["accepted_values"]["arguments"]["values"]]
                    con.execute("create or replace temp table allowed as select unnest(?) as v", [values])
                    failures[f"{name} accepted_values {c}"] = n(
                        f"select count(*) from {name} where {c} is not null "
                        f"and cast({c} as varchar) not in (select v from allowed)")
                elif isinstance(test, dict) and "relationships" in test:
                    failures[f"{name} relationships {c}"] = n(
                        f"select count(*) from {name} where {c} not in (select topic_key from {topics})")
    return failures


def write_table(cat, client, con, relation: str, ident: tuple[str, str]) -> int:
    import pyarrow.parquet as pq
    from pyiceberg.schema import Schema
    from pyiceberg.types import NestedField

    arrow = con.sql(f"select * from {relation}").to_arrow_table()
    alias = {"TIMESTAMP WITH TIME ZONE": "TIMESTAMPTZ"}
    columns = [(r[0], alias.get(r[1], r[1])) for r in con.sql(f"describe {relation}").fetchall()]
    buf = io.BytesIO()
    pq.write_table(arrow, buf)
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    key = f"{SCRATCH}/silver/{ident[1]}/{ident[1]}-trial.parquet"
    client.put_object(Bucket=bucket, Key=key, Body=buf.getvalue())
    try:
        cat.create_namespace(SCRATCH)
    except Exception:  # noqa: BLE001
        pass
    schema = Schema(*[NestedField(i, c, bf.TYPES[k], required=False) for i, (c, k) in enumerate(columns, start=1)])
    table = cat.create_table(ident, schema=schema)
    with table.transaction() as tx:
        tx.set_properties(**{"schema.name-mapping.default": table.schema().name_mapping.model_dump_json()})
    cat.load_table(ident).add_files([f"s3://{bucket}/{key}"])
    return arrow.num_rows


def same(con, n, a: str, b: str) -> str:
    left = n(f"select count(*) from (select * from {a} except all select * from {b})")
    right = n(f"select count(*) from (select * from {b} except all select * from {a})")
    return f"{n(f'select count(*) from {a}')} vs {n(f'select count(*) from {b}')} rows, {left}/{right} differ"


def gold(cat, con, n, source: str, table: str, stage: str) -> dict:
    from warehouse import observations

    observations.annotate = lambda level, title, payload=None, *a, **k: print("BUILDER", level, title, payload,
                                                                             flush=True)
    observations.SOURCES[source]["tables"] = {table: ((SCRATCH, table), stage)}
    summary = observations.run(["--source", source, "--trial", SCRATCH, "--only", table, "--minutes", "20",
                                "--workers", "1"])
    for name in ("observations", "series", "measures", "geography"):
        con.register(f"{source}_{name}", cat.load_table((SCRATCH, f"{source}_{name}")).scan().to_arrow())
    return {k: v for k, v in summary.items() if len(str(v)) < 300}


def spots(n, last_g: str) -> dict:
    top = n("select s.breakdown_json from gdelt_observations o join gdelt_series s using (series_key) where "
            "o.measure_key like '%volraw%' group by s.breakdown_json order by count(*) desc, s.breakdown_json limit 1")
    return {
        "gdelt_topic": top,
        "gdelt_topics_in_gold": n("select count(distinct breakdown_json) from gdelt_series"),
        "gdelt_articles_last_14_days": n(
            f"select string_agg(cast(o.date_key as varchar) || '=' || cast(o.value as bigint), ' ' order by "
            f"o.date_key) from gdelt_observations o join gdelt_series s using (series_key) where "
            f"o.measure_key like '%volraw%' and s.breakdown_json = '{top}' and o.date_key > {last_g} - 14"),
        "gdelt_tone_last_7_days": n(
            f"select string_agg(cast(o.date_key as varchar) || '=' || round(o.value, 3), ' ' order by o.date_key) "
            f"from gdelt_observations o join gdelt_series s using (series_key) where o.measure_key like '%tone%' "
            f"and s.breakdown_json = '{top}' and o.date_key > {last_g} - 7"),
        "gdelt_top_topic_last_day": n(
            f"select s.breakdown_json || ' ' || cast(o.value as bigint) || ' on ' || o.date_key from "
            f"gdelt_observations o join gdelt_series s using (series_key) where o.measure_key like '%volraw%' and "
            f"o.date_key = {last_g} order by o.value desc limit 1"),
        "wiki_pl_inflacja_last_7_days": n(
            "select string_agg(cast(o.date_key as varchar) || '=' || cast(o.value as bigint), ' ' order by "
            "o.date_key) from wikimedia_pageviews_observations o join wikimedia_pageviews_series s using "
            "(series_key) where s.breakdown_json = '{\"project\":\"pl.wikipedia\",\"article\":\"Inflacja\"}' "
            "and o.date_key > (select max(date_key) from wikimedia_pageviews_observations) - 7"),
        "wiki_top_article_total": n(
            "select s.breakdown_json || ' ' || cast(sum(o.value) as bigint) from "
            "wikimedia_pageviews_observations o join wikimedia_pageviews_series s using (series_key) group "
            "by s.breakdown_json order by sum(o.value) desc limit 1"),
        "wiki_zero_series": n("select count(distinct o.series_key) || ' series; top: ' || coalesce((select "
                              "s.breakdown_json || ' ' || count(*) from wikimedia_pageviews_observations o join "
                              "wikimedia_pageviews_series s using (series_key) where o.value = 0 group by s.breakdown_json order by "
                              "count(*) desc limit 1), '') from wikimedia_pageviews_observations o where o.value = 0"),
    }


def main(argv) -> int:
    client = s3()
    cat = bf.retry(catalog, "catalog")
    con = duckdb.connect()
    def n(q):
        rows = con.sql(q).fetchall()
        return rows[0][0] if rows else None
    os.environ["GITHUB_ACTIONS"] = "true"
    ok = True
    try:
        con.register("b_gdelt", cat.load_table(("bronze", "gdelt_timeline")).scan().to_arrow())
        con.register("b_wiki", cat.load_table(("bronze", "wiki_pageviews")).scan().to_arrow())
        con.sql(f"create table topic_signal as select * from read_csv('{ROOT}/warehouse/seeds/topic_signal.csv', "
                f"all_varchar = true)")
        con.sql(f"create table topic as select * from read_csv('{ROOT}/warehouse/seeds/topic.csv', all_varchar=true)")
        t = {"gdelt_timeline": "b_gdelt", "wiki_pageviews": "b_wiki", "topic_signal": "topic_signal",
             "gdelt_daily": "gdelt_daily", "wiki_article_views": "wiki_article_views"}
        con.sql("create table gdelt_daily as " + model("warehouse/models/silver/gdelt/gdelt_daily.sql", t))
        con.sql("create table wiki_article_views as "
                + model("warehouse/models/silver/wikimedia_pageviews/wiki_article_views.sql", t))
        con.sql("create table topic_volume as " + model("warehouse/models/silver/topics/topic_volume.sql", t))
        con.sql("create table topic_attention as " + model("warehouse/models/silver/topics/topic_attention.sql", t))
        con.sql("create table old_volume as " + render((DEV / "old_topic_volume.sql").read_text(), t))
        con.sql("create table old_attention as " + render((DEV / "old_topic_attention.sql").read_text(), t))

        # --- probe facts behind the rules
        g = "b_gdelt"
        probe = {
            "bronze_rows": f"gdelt {n(f'select count(*) from {g}')}, wiki {n('select count(*) from b_wiki')}",
            "bronze_files": f"gdelt {n(f'select count(distinct raw_sha256) from {g}')}, "
                            f"wiki {n('select count(distinct raw_sha256) from b_wiki')}",
            "gdelt_entities": n(f"select count(distinct entity) || ' (' || count(distinct topic_key) || ' topics)' "
                                f"from {g}"),
            "gdelt_time_of_day": n(f"select string_agg(t || '=' || c, ' ') from (select substr(date_text, 9) t, "
                                   f"count(*) c from {g} group by 1 order by 2 desc limit 5)"),
            "gdelt_series_names": n(f"select string_agg(mode || ':' || coalesce(series, 'NULL') || '=' || c, ' ') "
                                    f"from (select mode, series, count(*) c from {g} group by all)"),
            "gdelt_points_per_file_day_max": n(f"select max(c) from (select raw_sha256, mode, left(date_text, 8), "
                                               f"count(*) c from {g} group by all)"),
            "gdelt_non_numeric": n(f"select count(*) || ' ' || coalesce(string_agg(distinct value_text, '|'), '') "
                                   f"from {g} where try_cast(value_text as double) is null"),
            "gdelt_norm_distinct_per_day": n("select coalesce(max(c), 0) || ' max, ' || count(*) filter (where c > 1) "
                                             "|| ' days with >1' from (select day, count(distinct norm) c from "
                                             "gdelt_daily where mode = 'volraw' group by day)"),
            "gdelt_zero_volume_days": n("select count(*) from gdelt_daily where mode = 'volraw' and value = 0"),
            "gdelt_tone_on_zero_volume": n("select count(*) || ' rows, values ' || coalesce(string_agg(distinct "
                                           "cast(t.value as varchar), '|'), '') from gdelt_daily t join gdelt_daily "
                                           "v on v.topic_key = t.topic_key and v.day = t.day and v.mode = 'volraw' "
                                           "and v.value = 0 where t.mode = 'tone'"),
            "gdelt_tone_zero_with_articles": n("select count(*) from gdelt_daily t join gdelt_daily v on v.topic_key ="
                                               " t.topic_key and v.day = t.day and v.mode = 'volraw' and v.value > 0"
                                               " where t.mode = 'tone' and t.value = 0"),
            "gdelt_tone_without_volraw": n("select count(*) from gdelt_daily t anti join gdelt_daily v on v.topic_key"
                                           " = t.topic_key and v.day = t.day and v.mode = 'volraw' "
                                           "where t.mode = 'tone'"),
            "gdelt_source_country": n("select string_agg(coalesce(source_country, 'NULL') || '=' || c, ' ') from "
                                      "(select source_country, count(*) c from gdelt_daily group by 1)"),
            "gdelt_last_points_in_silver": n("select string_agg(mode || '=' || c || ' (zero ' || z || ')', ' ') from "
                                             "(select mode, count(*) c, count(*) filter (where value = 0) z from "
                                             "gdelt_daily where last_point_of_file group by 1)"),
            "gdelt_tone_dropped_zero_volume": n("select count(*) from gdelt_daily t where t.mode = 'tone' and not "
                                                "t.last_point_of_file and exists (select 1 from gdelt_daily v where "
                                                "v.mode = 'volraw' and v.value = 0 and not v.last_point_of_file and "
                                                "v.topic_key = t.topic_key and v.day = t.day)"),
            "gdelt_days": n("select min(day) || '..' || max(day) || ' (' || count(distinct day) || ')' "
                            "from gdelt_daily"),
            "wiki_entities_vs_articles": n("select count(distinct entity) || ' entities, ' || count(distinct project "
                                           "|| ':' || article) || ' articles' from b_wiki"),
            "wiki_zero_views": n("select count(*) from wiki_article_views where views = 0"),
            "wiki_days": n("select min(day) || '..' || max(day) || ' (' || count(distinct day) || ')' "
                           "from wiki_article_views"),
            "wiki_articles_without_all_days": n("select count(*) from (select project, article, count(*) c from "
                                                "wiki_article_views group by all) where c < (select count(distinct day)"
                                                " from wiki_article_views)"),
        }
        annotate("notice", "topic gold trial: probe", probe)

        # --- Silver: rows, tests, refactor equal to main
        failures = {}
        failures.update(yml_tests(con, n, ROOT / "warehouse/models/silver/gdelt/_gdelt.yml", "topic"))
        failures.update(yml_tests(con, n, ROOT / "warehouse/models/silver/wikimedia_pageviews/"
                                  "_wikimedia_pageviews.yml", "topic"))
        failures.update(yml_tests(con, n, ROOT / "warehouse/models/silver/topics/_topics.yml", "topic"))
        for test in ("gdelt_daily_complete", "gdelt_entities_in_silver", "wiki_article_views_complete",
                     "wikimedia_pageviews_entities_in_silver"):
            rows = con.sql(f"select * from ({model(f'warehouse/tests/{test}.sql', t)}) limit 5").fetchall()
            failures[test] = len(rows)
            if rows:
                print(test, rows, flush=True)
        silver = {
            "gdelt_daily": n("select sum(c) || ' rows: ' || string_agg(mode || '=' || c, ' ') from (select mode, "
                             "count(*) c from gdelt_daily group by 1)"),
            "wiki_article_views": n("select count(*) from wiki_article_views"),
            "topic_volume_vs_main": same(con, n, "topic_volume", "old_volume"),
            "topic_attention_vs_main": same(con, n, "topic_attention", "old_attention"),
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        silver_ok = not any(failures.values()) and silver["topic_volume_vs_main"].endswith(" 0/0 differ") \
            and silver["topic_attention_vs_main"].endswith(" 0/0 differ")
        ok &= silver_ok
        annotate("notice" if silver_ok else "error", "topic gold trial: silver", silver)

        # --- Gold through the real builder
        rows = {"gdelt": write_table(cat, client, con, "gdelt_daily", (SCRATCH, "gdelt_daily")),
                "wiki": write_table(cat, client, con, "wiki_article_views", (SCRATCH, "wiki_article_views"))}
        try:
            rejected_tables = []
            for source, table, stage in (("gdelt", "gdelt_daily", "gold_gdelt_build"),
                                         ("wikimedia_pageviews", "wiki_article_views",
                                          "gold_wikimedia_pageviews_build")):
                summary = gold(cat, con, n, source, table, stage)
                o = f"{source}_observations"
                expected = {
                    "gdelt": "select count(*) from gdelt_daily t where not last_point_of_file and (mode = 'volraw' or "
                             "exists (select 1 from gdelt_daily v where v.mode = 'volraw' and v.value > 0 and not "
                             "v.last_point_of_file and v.topic_key = t.topic_key and v.day = t.day))",
                    "wikimedia_pageviews": "select count(*) from wiki_article_views",
                }[source]
                stats = {
                    "builder": summary,
                    "silver_rows_written": rows["gdelt" if source == "gdelt" else "wiki"],
                    "rows": n(f"select count(*) from {o}"),
                    "expected_rows": n(expected),
                    "series": n(f"select count(*) from {source}_series"),
                    "measures": n(f"select string_agg(measure_key || ' ' || unit_key, '; ') from {source}_measures"),
                    "dup_series_date": n(f"select count(*) from (select 1 from {o} group by series_key, date_key "
                                         f"having count(*) > 1)"),
                    "frequencies": n(f"select string_agg(distinct frequency, ',') from {o}"),
                    "geography": n(f"select string_agg(geography_key || '=' || c, ' ') from (select geography_key, "
                                   f"count(*) c from {o} group by 1)"),
                    "date_range": n(f"select min(date_key) || '..' || max(date_key) from {o}"),
                    "null_values": n(f"select count(*) from {o} where value is null"),
                    "zero_values": n(f"select count(*) from {o} where value = 0"),
                    "zeros_per_measure": n(f"select coalesce(string_agg(measure_key || '=' || z, '; '), 'none') from "
                                           f"(select measure_key, count(*) filter (where value = 0) z from {o} "
                                           f"group by 1)"),
                    "rows_per_measure": n(f"select string_agg(measure_key || '=' || c, '; ') from (select "
                                          f"measure_key, count(*) c from {o} group by 1)"),
                    "tone_zeros": n(f"select count(*) from {o} where value = 0 and measure_key like '%tone%'"),
                    "min_max": n(f"select string_agg(measure_key || ' ' || mn || '..' || mx, '; ') from (select "
                                 f"measure_key, min(value) mn, max(value) mx from {o} group by 1)"),
                }
                g_ok = summary.get("result") == "complete" and stats["rows"] == stats["expected_rows"] \
                    and not stats["dup_series_date"] and stats["frequencies"] == "D" and not stats["null_values"] \
                    and not stats["tone_zeros"]
                ok &= g_ok
                annotate("notice" if g_ok else "error", f"topic gold trial: {source} gold", stats)
            try:
                rejected_tables = cat.load_table((SCRATCH, "observations_rejected")).scan().to_arrow().to_pylist()
            except Exception:  # noqa: BLE001
                rejected_tables = []
            last_g = "(select max(date_key) from gdelt_observations where measure_key like '%volraw%')"
            try:
                spot = spots(n, last_g)
            except Exception as exc:  # noqa: BLE001
                spot = {"error": str(exc)[:300]}
            spot["rejected"] = [{k: str(v)[:160] for k, v in r.items()} for r in rejected_tables][:3]
            ok &= not rejected_tables
            annotate("notice", "topic gold trial: values", spot)
        finally:
            pass
    finally:
        removed = 0
        bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{SCRATCH}/"):
            for obj in page.get("Contents", []):
                client.delete_object(Bucket=bucket, Key=obj["Key"])
                removed += 1
        dropped = []
        try:
            for ident in cat.list_tables(SCRATCH):
                cat.drop_table(ident)
                dropped.append(ident[-1])
            cat.drop_namespace(SCRATCH)
        except Exception as exc:  # noqa: BLE001
            print("drop failed", exc)
        left = sum(len(p.get("Contents", [])) for p in
                   client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{SCRATCH}/"))
        annotate("notice", "topic gold trial: cleanup", {"objects_removed": removed, "tables_dropped": dropped,
                                                         "objects_left": left})
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
