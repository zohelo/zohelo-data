"""Read-only probe (reliability, Sunday build 29 Nov): why test gus_strateg_indicators_complete returns 1 row.

Attaches the production catalog read-only, reads bronze.gus_strateg_records and silver.gus_strateg_indicators.
Writes nothing. Deleted with the test/ branch.
"""

from __future__ import annotations

import json
import os
import sys

from dbt.adapters.duckdb.credentials import Attachment
from dbt.adapters.duckdb.secrets import Secret
import duckdb
import jinja2
import yaml

from ingestion.common.report import annotate


def rendered(value):
    env = jinja2.Environment()
    env.globals["env_var"] = lambda name, default=None: os.environ.get(name, default)
    if isinstance(value, dict):
        return {k: rendered(v) for k, v in value.items()}
    return env.from_string(value).render() if isinstance(value, str) else value


def note(title, data):
    text = json.dumps(data, default=str, ensure_ascii=False)
    print(f"### {title}: {text}", flush=True)
    annotate("notice", title, json.loads(text) if len(text) <= 3900 else {"truncated": text[:3800]})


def q(con, sql, limit=40):
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        return {"cols": cols, "rows": [[str(v)[:160] for v in r] for r in cur.fetchall()][:limit]}
    except duckdb.Error as exc:
        return {"error": str(exc)[:400]}


def main() -> int:
    prod = yaml.safe_load(open("warehouse/profiles.yml"))["zohelo"]["outputs"]["prod"]
    con = duckdb.connect()
    for ext in prod.get("extensions", []):
        con.execute(f"install {ext}").fetchall()
        con.execute(f"load {ext}").fetchall()
    for s in prod["secrets"]:
        s = {k: rendered(v) for k, v in s.items()}
        con.execute(Secret.create(secret_type=s.pop("type"), name=s.pop("name"), **s).to_sql()).fetchall()
    a = {k: rendered(v) for k, v in prod["attach"][0].items()}
    a["alias"] = "lake"
    con.execute(Attachment(**{**a, "read_only": True}).to_sql()).fetchall()
    b = "lake.bronze.gus_strateg_records"
    s = "lake.silver.gus_strateg_indicators"
    note("1 bronze copies", q(con, f"select entity, record_kind, source_version, ingested_at, raw_sha256[1:12] sha, count(*) n from {b} group by all order by 3 desc, 2"))
    note("2 silver indicators", q(con, f"select count(*) n, count(distinct (indicator_id, dimension_id)) pairs, count(*) filter (where territory_levels_json is null) no_levels, count(*) filter (where years_json is null) no_years, max(source_version) v from {s}"))
    note("3 silver missing levels/years", q(con, f"select indicator_id, dimension_id, indicator_name_pl, unit_code, target_territory_code, territory_levels_json, years_json, source_version from {s} where territory_levels_json is null or years_json is null"))
    bad = f"select indicator_id, dimension_id from {s} where territory_levels_json is null or years_json is null"
    note("4 values of those indicators", q(con, f"select r.indicator_id, r.dimension_id, r.level_id, count(*) n, min(period) p0, max(period) p1 from {b} r join ({bad}) x on r.indicator_id = cast(x.indicator_id as varchar) and r.dimension_id = cast(x.dimension_id as varchar) where record_kind = 'value' group by all"))
    note("5 bronze indicator rows of those, all copies", q(con, f"select r.source_version, r.indicator_id, r.dimension_id, r.territory_levels_json, r.years_json, r.base_value_json[1:80] b, r.target_value_json[1:80] t from {b} r join ({bad}) x on r.indicator_id = cast(x.indicator_id as varchar) and r.dimension_id = cast(x.dimension_id as varchar) where record_kind = 'indicator' order by 1 desc"))
    note("6 levels/years sample", q(con, f"select indicator_id, dimension_id, territory_levels_json, years_json[1:120] from {s} order by 1, 2 limit 5"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
