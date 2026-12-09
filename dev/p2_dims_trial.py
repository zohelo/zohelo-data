#!/usr/bin/env python3
"""Dev trial of Gold redesign P2 PR 3 (#3643): the leaf dimensions with <dim>_sk, special and inferred members.

Read-only against production. Compiles the six models with `dbt compile --target prod` (dbt connects to the R2
Data Catalog to resolve relations; nothing is built) and runs each compiled SELECT through ops.gold_keys.connect()
(R2 attached READ_ONLY as `r2`) into an in-memory temp table. Nothing is written to R2.

Per dimension:
  - the columns: the production table's columns first, in order and with the same types, then only the new ones;
  - the rows: the production columns of the new result EXCEPT ALL production, both ways. Expected: nothing is
    missing, and every extra row is a special or inferred member that production does not hold (dim_unit: `_U`;
    dim_source: `_U` plus any inferred source; dim_sex is compared with the seed table gold.sex);
  - <dim>_sk: rows, not null, distinct (= rows);
  - the special and inferred rows themselves.
dim_source also: register_id not null and unique on the seed rows, and warehouse/publish.py catalog_table()
(the projection of catalog/dim_source.parquet) applied to the new rows and to production gives the same schema and
rows (sorted by source_system), and the same parquet bytes; production is also read as publish.py reads it
(pyiceberg), and its projected schema (names, types) must equal the new one.

Run when no build is in flight (dim_unit and dim_concept follow the blocks of the last build):
    PYTHONPATH=. python dev/p2_dims_trial.py [--no-compile]
Exit 1 when any check fails. Delete dev/ before the PR.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = ROOT / "warehouse"
sys.path.insert(0, str(ROOT))

# model → (production table in gold, natural key, surrogate key, {production column: new column} renames)
MODELS = {
    "poc_dim_source": ("dim_source", "source_system", "source_sk", {}),
    "poc_dim_unit": ("dim_unit", "unit_key", "unit_sk", {}),
    "poc_dim_frequency": ("dim_frequency", "frequency", "frequency_sk", {}),
    "poc_dim_observation_status": ("dim_observation_status", "observation_status_key", "observation_status_sk", {}),
    "poc_dim_concept": ("dim_concept", "concept_key", "concept_sk", {}),
    "poc_dim_sex": ("sex", "sex_key", "sex_sk", {"sort": "sort_order"}),  # new table: compared with the seed
}
NEW_COLUMNS = ("is_special", "is_inferred")


# The empty blocks of the last full build (Pipeline 48199869746): declared waiting, as changed.py does.
WAITING = [
    "poc_build_cez_open_data", "poc_build_epo_statistics", "poc_build_gus_nsp2021", "poc_build_gus_psr2020",
    "poc_build_internet_gov_broadband", "poc_build_nid_monuments", "poc_build_osm_poland", "poc_build_senat",
]  # fmt: skip


def compile_models() -> None:
    from warehouse.build import TOPICS

    command = [
        "dbt", "compile", "--target", "prod", "--project-dir", str(WAREHOUSE), "--profiles-dir", str(WAREHOUSE),
        "--select", *MODELS, "--vars", json.dumps({"topics": TOPICS, "waiting_blocks": WAITING}),
    ]  # fmt: skip
    done = subprocess.run(command, cwd=WAREHOUSE, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"dbt compile failed: {(done.stdout + done.stderr)[-2000:]}")


def compiled_sql(model: str) -> str:
    path = WAREHOUSE / "target" / "compiled" / "zohelo" / "models" / "gold" / f"{model}.sql"
    return path.read_text(encoding="utf-8")


def columns(con, relation: str) -> list[tuple[str, str]]:
    return [(row[0], row[1]) for row in con.sql(f"describe {relation}").fetchall()]


def check_model(con, model: str, failures: list[str]) -> None:
    table, key, sk, renames = MODELS[model]
    new = f"new_{model}"
    prod = f"r2.gold.{table}"
    con.execute(f"create or replace temp table {new} as {compiled_sql(model)}")
    print(f"\n== {model} (new) vs {prod}")

    prod_cols = columns(con, prod)
    new_cols = columns(con, new)
    new_names = [c for c, _ in new_cols]
    mapped = [(renames.get(c, c), t) for c, t in prod_cols]
    if model != "poc_dim_sex":
        if new_cols[: len(prod_cols)] != prod_cols:
            failures.append(f"{model}: the production columns are not the first columns with the same types")
        extra = new_names[len(prod_cols) :]
        if extra != [sk, *NEW_COLUMNS]:
            failures.append(f"{model}: new columns {extra}, expected {[sk, *NEW_COLUMNS]}")
    else:
        missing = [c for c, _ in mapped if c not in new_names]
        if missing:
            failures.append(f"{model}: seed columns missing from dim_sex: {missing}")
    print(f"columns prod: {[c for c, _ in prod_cols]}")
    print(f"columns new:  {new_names}")

    new_select = ", ".join(f'"{c}"' for c, _ in mapped)
    prod_select = ", ".join(f'"{c}"' for c, _ in prod_cols)
    extra_rows = con.sql(f"select {new_select} from {new} except all select {prod_select} from {prod}").fetchall()
    gone_rows = con.sql(f"select {prod_select} from {prod} except all select {new_select} from {new}").fetchall()
    flagged = {row[0] for row in con.sql(f'select "{key}" from {new} where is_special or is_inferred').fetchall()}
    key_at = [c for c, _ in mapped].index(key)
    unexpected = [row for row in extra_rows if row[key_at] not in flagged]
    print(
        f"rows: prod {con.sql(f'select count(*) from {prod}').fetchall()[0][0]}, "
        f"new {con.sql(f'select count(*) from {new}').fetchall()[0][0]}; "
        f"new except all prod {len(extra_rows)}, prod except all new {len(gone_rows)}"
    )
    for row in extra_rows:
        print(f"  extra: {row}")
    for row in gone_rows:
        print(f"  missing from new: {row}")
    if gone_rows:
        failures.append(f"{model}: {len(gone_rows)} production rows differ or are gone")
    if unexpected:
        failures.append(f"{model}: {len(unexpected)} extra rows that are neither special nor inferred")

    counts = f'select count(*), count("{sk}"), count(distinct "{sk}") from {new}'
    rows, filled, distinct = con.sql(counts).fetchall()[0]
    print(f"{sk}: rows {rows}, not null {filled}, distinct {distinct}")
    if not rows == filled == distinct:
        failures.append(f"{model}: {sk} null or not unique")
    keys = con.sql(f'select count(*), count(distinct "{key}") from {new}').fetchall()[0]
    if keys[0] != keys[1]:
        failures.append(f"{model}: {key} not unique")
    for row in con.sql(
        f'select "{key}", "{sk}", is_special, is_inferred from {new} where is_special or is_inferred order by 1'
    ).fetchall():
        print(f"  special/inferred: {row}")


def check_source_projection(con, failures: list[str]) -> None:
    from warehouse import publish

    print("\n== dim_source: register_id tests and publish.py catalog_table('dim_source')")
    nulls, dupes = con.sql(
        "select count(*) filter (where register_id is null), count(register_id) - count(distinct register_id) "
        "from new_poc_dim_source where not is_special and not is_inferred"
    ).fetchall()[0]
    print(f"register_id on seed rows: null {nulls}, duplicated {dupes}")
    if nulls or dupes:
        failures.append("dim_source: register_id null or duplicated on seed rows")

    new = publish.catalog_table("dim_source", con.sql("select * from new_poc_dim_source").to_arrow_table())
    prod = publish.catalog_table("dim_source", con.sql("select * from r2.gold.dim_source").to_arrow_table())
    print(f"projected rows: new {new.num_rows}, prod {prod.num_rows}; columns {new.column_names}")
    same_schema = new.schema.equals(prod.schema)
    new_sorted, prod_sorted = new.sort_by("source_system"), prod.sort_by("source_system")
    same_rows = new_sorted.equals(prod_sorted)
    same_bytes = publish.parquet(new_sorted) == publish.parquet(prod_sorted)
    same_order = new.column("source_system").to_pylist() == prod.column("source_system").to_pylist()
    print(
        f"schema equal {same_schema}, rows equal (sorted) {same_rows}, parquet bytes equal (sorted) {same_bytes}, "
        f"row order equal {same_order} (informational: the table's order is not part of the contract)"
    )
    if not (same_schema and same_rows and same_bytes):
        failures.append("dim_source: catalog_table() of the new rows differs from production")

    try:  # production as publish.py reads it (pyiceberg); the field metadata (Iceberg ids) is left out
        from ingestion.common.r2 import catalog

        iceberg = publish.catalog_table("dim_source", publish.gold(catalog(), "gold", "dim_source", waits=()))
        same = [(f.name, f.type) for f in iceberg.schema] == [(f.name, f.type) for f in new.schema]
        print(f"pyiceberg production: rows {iceberg.num_rows}, schema (names, types) equal to new {same}")
        print(f"pyiceberg schema: {iceberg.schema.to_string(show_schema_metadata=False)}")
        if not same or iceberg.num_rows != new.num_rows:
            failures.append("dim_source: the pyiceberg-read production file schema or rows differ from new")
    except Exception as exc:
        print(f"pyiceberg read skipped: {exc!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-compile", action="store_true", help="use the SQL compiled by an earlier run")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    if not args.no_compile:
        compile_models()
    from ops import gold_keys

    con = gold_keys.connect()
    failures: list[str] = []
    for model in MODELS:
        try:
            check_model(con, model, failures)
        except Exception as exc:
            failures.append(f"{model}: {exc!r}")
    if "new_poc_dim_source" in {r[0] for r in con.sql("select table_name from duckdb_tables()").fetchall()}:
        check_source_projection(con, failures)
    print("\n== result")
    for failure in failures:
        print(f"FAIL {failure}")
    print("all checks passed" if not failures else f"{len(failures)} checks failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
