"""Read-only probe (reliability, Sunday build 29 Nov): what the new ids_series_observed_only test would return (#2813).

Attaches the production catalog read-only, reads silver.ids_series.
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
    t = "lake.silver.ids_series"
    note("ids 1 counts", q(con, f"select in_series_metadata, count(*) n from {t} group by all"))
    note("ids 2 observed-only", q(con, f"select series_code, series_name from {t} where not in_series_metadata"))
    note("ids 3 case matches", q(con, f"select o.series_code, d.series_code from {t} o join {t} d on upper(trim(o.series_code)) = upper(trim(d.series_code)) where not o.in_series_metadata and d.in_series_metadata"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
