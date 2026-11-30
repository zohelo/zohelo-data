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
    a["alias"] = "r2"  # the alias the compiled model SQL uses
    con.execute(Attachment(**{**a, "read_only": True}).to_sql()).fetchall()
    d = "r2.gold.dim_dataset"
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
            f"select distinct d.source_key from {d} d left join r2.gold.source s on s.source_key = d.source_key "
            f"where s.name_en is null or trim(s.name_en) = ''",
        ),
    )
    note("names 5 sources", q(con, f"select count(distinct source_key) from {d}"))
    # The model of the fix branch, compiled offline (target prod), run read-only against production.
    with open("dev/dim_dataset_new.sql", encoding="utf-8") as handle:
        new = handle.read()
    con.execute(f"create temp table new_ds as {new}")
    with open("dev/dim_dataset_main.sql", encoding="utf-8") as handle:
        con.execute(f"create temp table main_ds as {handle.read()}")
    note(
        "new 6 outside the probe regex",
        q(
            con,
            f"select n.source_key, n.code, o.name old_name, n.name new_name from new_ds n join main_ds o "
            f"using (dataset_key) where n.name is distinct from o.name and not (o.name is null or trim(o.name) = '' "
            f"or regexp_matches(o.name, '{FILE_LIKE}'))",
            20,
        ),
    )
    note(
        "new 5 vs main model on the same data",
        q(
            con,
            f"select (select count(*) from new_ds) new_rows, (select count(*) from main_ds) main_rows, "
            f"(select count(*) from new_ds n full join main_ds o using (dataset_key) "
            f"where n.dataset_key is null or o.dataset_key is null) key_diff, "
            f"(select count(*) from new_ds n join main_ds o using (dataset_key) where n.name is distinct from o.name) "
            f"names_changed, "
            f"(select count(*) from new_ds n join main_ds o using (dataset_key) where n.name is distinct from o.name "
            f"and not (o.name is null or trim(o.name) = '' or regexp_matches(o.name, '{FILE_LIKE}'))) "
            f"changed_outside_rule, "
            f"(select count(*) from new_ds n join main_ds o using (dataset_key) where "
            f"(n.source_key, n.code, n.status, n.published_version, n.landed_version, n.in_bronze, n.silver_rows, "
            f"n.files, n.checked_at) is distinct from (o.source_key, o.code, o.status, o.published_version, "
            f"o.landed_version, o.in_bronze, o.silver_rows, o.files, o.checked_at)) other_cols_diff",
        ),
    )
    note("new 1 totals", q(con, f"select {flags} from new_ds"))
    note(
        "new 2 rows and keys vs today",
        q(
            con,
            f"select (select count(*) from new_ds) new_rows, (select count(*) from {d}) old_rows, "
            f"(select count(*) from new_ds n full join {d} o using (dataset_key) "
            f"where n.dataset_key is null or o.dataset_key is null) key_diff, "
            f"(select count(*) from new_ds n join {d} o using (dataset_key) where n.name is distinct from o.name) "
            f"names_changed, "
            f"(select count(*) from new_ds n join {d} o using (dataset_key) where n.name is distinct from o.name "
            f"and not (o.name is null or trim(o.name) = '' or regexp_matches(o.name, '{FILE_LIKE}'))) "
            f"changed_outside_rule, "
            f"(select count(*) from new_ds n join {d} o using (dataset_key) where "
            f"(n.status, n.published_version, n.landed_version, n.in_bronze, n.silver_rows, n.files) is distinct from "
            f"(o.status, o.published_version, o.landed_version, o.in_bronze, o.silver_rows, o.files)) other_cols_diff",
        ),
    )
    note(
        "new 3 unchanged sources",
        q(
            con,
            f"select n.source_key, count(*) rows, count(*) filter (where n.name is distinct from o.name) changed "
            f"from new_ds n join {d} o using (dataset_key) where n.source_key in "
            f"('gus_bdl','gus_dbw','opendata_org','gleif','mf_biala_lista','eurostat') group by all order by 1",
        ),
    )
    note(
        "new 4 samples",
        q(
            con,
            f"select n.source_key, n.code, o.name old_name, n.name new_name from new_ds n join {d} o using (dataset_key) "
            f"where n.name is distinct from o.name "
            f"qualify row_number() over (partition by n.source_key order by n.code) = 1 order by 1 limit 25",
            25,
        ),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
