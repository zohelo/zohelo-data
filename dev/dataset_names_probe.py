"""Read-only probe (reliability, #2512): names in gold.dim_dataset that are Landing file names or empty.

Attaches the production catalog read-only, reads gold.dim_dataset and gold.source. Writes nothing.
Deleted with the test/ branch.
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

FILE_LIKE = r"^[0-9]{8}T[0-9]{6}Z__[0-9]{8}T[0-9]{6}Z\.[a-z]+$"
ANY_FILE = r"\.(json|zip|csv|xml|xlsx?|gz|parquet|txt|7z)$"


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
    d = "lake.gold.dim_dataset"
    flags = (
        f"count(*) as n, count(*) filter (where regexp_matches(name, '{FILE_LIKE}')) as file_like, "
        f"count(*) filter (where name is null or trim(name) = '') as empty, "
        f"count(*) filter (where regexp_matches(lower(name), '{ANY_FILE}')) as any_file_ext"
    )
    note("names 1 totals", q(con, f"select {flags} from {d}"))
    note(
        "names 2 by source (flagged only)",
        q(
            con,
            f"select source_key, {flags} from {d} group by source_key "
            f"having file_like + empty + any_file_ext > 0 order by n desc",
            60,
        ),
    )
    note(
        "names 3 samples",
        q(
            con,
            f"select source_key, code, name from {d} where name is null or trim(name) = '' "
            f"or regexp_matches(lower(name), '{ANY_FILE}') "
            f"qualify row_number() over (partition by source_key order by code) <= 3",
            40,
        ),
    )
    note(
        "names 4 sources without name_en",
        q(
            con,
            f"select distinct d.source_key from {d} d left join lake.gold.source s on s.source_key = d.source_key "
            f"where s.name_en is null or trim(s.name_en) = ''",
        ),
    )
    note("names 5 sources", q(con, f"select count(distinct source_key) from {d}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
