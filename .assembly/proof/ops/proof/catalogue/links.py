"""Scenario check of CAT-002: what is made from what.

Written by the architect before the code. The names of warehouse/catalogue/links.py are agreed in
.assembly/agreed/warehouse/catalogue/links.py. What the coder also has to know:

    links()    Reads only files below root, answers every step once, sorted. These are the steps:
      1  source:<s> -> bronze.<t>: every table of the group bronze in warehouse/models/bronze/*.yml ("sources", s is the
         "name" of the entry, the group its "schema").
      2  bronze.<t> -> silver.<t>: a table of the group silver in these files that has a table of the same name in
         bronze. Without one: source:<s> -> silver.<t> for the source whose folder "loaded_by" (under "meta" of its
         entry) holds a *.py file with "<t>" in quotes.
      3  model -> model: every ref('<file>') and source('<entry>', '<t>') of a model in the folders silver, gold and
         gold_stage of warehouse/models, .sql and .py (dbt.ref, dbt.source), double quotes too. Comments ({# #}, -- to
         the end of the line, # in .py) do not count. A model stands in the group of its folder, or in <g> when its
         config holds schema=var('<g>_schema' ('meta_schema': meta), under the alias of its config(alias='...'), else
         under its file name. A ref to a name without a model (a list of settings) is no step, nor is a step from a
         table to itself.
      4  table -> gold.fact_<a>_<f>: for a source <s> whose rows a program writes into the facts. The table is
         gold_stage.<alias> of the model that 'block_model' names in the macro poc_source__<s>
         (warehouse/macros/sources/*.sql); and, when there is a file warehouse/entity/gold_<s>_build.sql, every
         silver.<t> under "gold_observations: tables:" of ingestion/sources/<s>.yaml (its keys), or without that name
         the tables of step 2 made from bronze tables of <s>. The facts are all models
         warehouse/models/gold/facts/fact_<a>_<f>.sql whose <a> is the subject_area (warehouse/seeds/domain.csv) of a
         domain_key that a row of the list indicator_subject gives to <s>. Files do not say which frequency a source
         has, so every frequency counts.
      5  gold.<fact> -> kpi:<k>: the names "fact" under config, meta of every metric of
         warehouse/semantic_models/kpi/<k>.yml.
      6  kpi:<k> -> file:v1/kpi/<k>/latest.json: for every KPI with the status "published" in the list kpi.
               A file or folder that is missing gives no steps and no error. A list <name> is every CSV file of
               warehouse/seed_rows/<name>/.
    models()   The names are those of step 3.
    before(), after()  Every name once, by the number of steps and then by name.
    main()     Writes meta.catalogue_link with the columns "from_name" and "to_name", all rows new in one step
               (overwrite), only when they differ from those that are there. It makes the group meta and the table when
               they are missing, asks for the store with r2.catalog() (from ingestion.common import r2), prints
               "<n> steps, written" or "<n> steps, no change" and answers 0.

warehouse/catalogue/steps.yaml: catalogue.links: {run: "warehouse.catalogue.links:main", after: catalogue.entries}
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists
from ops.proof.step_line import step_line
from ops.proof.store import Store

PROVES = ["warehouse/catalogue/links.py", "warehouse/catalogue/steps.yaml"]
ROOT = Path(__file__).resolve().parents[3]
MODELS = "warehouse/models"
# 12 facts of four subjects; the lists give gus_dbw all of them and nbp only the prices.
AREAS = {"labour.employment": "labour_market", "economy.prices": "prices"}
AREAS |= {"labour.income_living": "living_conditions", "economy.national_accounts": "national_accounts"}
FACTS = [f"fact_{area}_{word}" for area in AREAS.values() for word in ("annual", "monthly", "quarterly")]
KPIS = ["unemployment_rate", *(f"kpi_{n}" for n in range(1, 9))]


def bronze(name: str, tables: tuple[str, ...]) -> dict[str, Any]:
    """The entry of a source."""
    meta = {"loaded_by": f"ingestion/to_bronze/{name}/"}
    return {"name": name, "schema": "bronze", "meta": meta, "tables": [{"name": table} for table in tables]}


def metric(fact: str) -> dict[str, Any]:
    """The description of one KPI for one fact."""
    return {"name": "x", "config": {"meta": {"fact": fact}}}


def folder() -> Path:
    """The program files: three sources, their clean tables, 12 facts and 10 KPIs, 9 of them published."""
    subjects = [("gus_dbw", key) for key in AREAS] + [("nbp", "economy.prices")]
    files: dict[str, Any] = {
        f"{MODELS}/bronze/gus_dbw.yml": {"sources": [bronze("gus_dbw", ("dbw_observations", "dbw_items"))]},
        f"{MODELS}/bronze/nbp.yml": {"sources": [bronze("nbp", ("nbp_rates",))]},
        f"{MODELS}/bronze/gleif.yml": {"sources": [bronze("gleif", ("gleif_rejected",))]},
        f"{MODELS}/bronze/sources.yml": {
            "sources": [
                {"name": "clean", "schema": "silver", "tables": [{"name": "dbw_observations"}, {"name": "gleif_names"}]}
            ]
        },
        "ingestion/to_bronze/gleif/entities.py": 'TABLES = {"gleif_names": "lei2"}\n',
        "ingestion/to_bronze/nbp/load.py": 'TABLE = "nbp_rates"\n',
        "warehouse/entity/gold_gus_dbw_build.sql": "select 1\n",
        "warehouse/entity/gold_ecb_build.sql": "select 1\n",
        "ingestion/sources/ecb.yaml": {"source_system": "ecb", "gold_observations": {"tables": {"ecb_rates": "b"}}},
        f"{MODELS}/silver/nbp/nbp_clean.sql": (
            "{# not ref('dbw_items_clean') #}\nselect * from {{ source('nbp', 'nbp_rates') }}  -- ref('x')\n"
        ),
        f"{MODELS}/gold/dim_words.sql": (
            "{{ config(alias='words', schema=var('meta_schema', 'meta')) }}\n"
            "select * from {{ ref('dbw_items_clean') }}\n"
        ),
        f"{MODELS}/silver/x.sql": "select 1 as one\n",
        f"{MODELS}/silver/dbw_items_clean.py": (
            '# dbt.ref(\'x\')\ndef model(dbt, session):\n    return dbt.source("gus_dbw", "dbw_items")\n'
        ),
        f"{MODELS}/gold_stage/poc_build_nbp.sql": (
            "{{ config(alias='build_nbp', tags=['a']) }}\nselect * from {{ ref('nbp_clean') }}, {{ ref('unit') }}\n"
        ),
        f"{MODELS}/gold/poc_dim_rate.sql": (
            "{{ config(alias='dim_rate') }}\nselect * from {{ ref(\"poc_build_nbp\") }}, {{ ref('poc_dim_rate') }}\n"
        ),
        "warehouse/macros/sources/nbp.sql": (
            "{% macro poc_source__nbp() %}\n    {{ return({'block_model': 'poc_build_nbp'}) }}\n{% endmacro %}\n"
        ),
        **{f"{MODELS}/gold/facts/{fact}.sql": "select 1 as value from {{ this }}\n" for fact in FACTS},
        "warehouse/semantic_models/kpi/unemployment_rate.yml": {"metrics": [metric("fact_labour_market_monthly")]},
        "warehouse/semantic_models/kpi/draft.yml": {"metrics": [metric("fact_prices_annual")]},
        **{
            f"warehouse/semantic_models/kpi/{key}.yml": {
                "metrics": [metric("fact_living_conditions_annual"), metric("fact_national_accounts_quarterly")]
            }
            for key in KPIS[1:]
        },
    }
    return lists(
        {
            "kpi": [*(kpi(key, status="published") for key in KPIS), kpi("draft")],
            "indicator_subject": [
                {"source_system": source, "measure_key_pattern": f"{source}:%", "domain_key": key, "evidence": "x"}
                for source, key in (*subjects, ("ecb", "economy.prices"))
            ],
        },
        files,
    )


def module() -> Any:
    """The program."""
    return importlib.import_module("warehouse.catalogue.links")


def chain(name: str) -> str:
    """The way back to the file of the publisher, in the words of the issue."""
    found = module().before(name, module().links(folder()))
    words = {"bronze": "bronze", "source:gus_dbw": "05_archive/gus_dbw"}
    return ", ".join(words.get(step, words.get(step.split(".")[0], step.split(".")[-1])) for step in found)


def used(name: str) -> str:
    """What is made from it, in numbers."""
    return str(module().used_by(name, module().links(folder())))


def step(store: Store) -> list[Any]:
    """The step twice: what it says and what the table holds."""
    out = io.StringIO()
    with mock.patch.object(module(), "ROOT", folder(), create=True), contextlib.redirect_stdout(out):
        codes = [module().main(), module().main()]
    rows = sorted((row["from_name"], row["to_name"]) for row in store.rows("meta.catalogue_link"))
    steps = module().links(folder())
    said = [line.replace(str(len(steps)), "n") for line in out.getvalue().strip().splitlines()]
    return [codes, said, rows == steps]


def main() -> int:
    """All scenarios of CAT-002."""
    cases = Cases()
    cases.same(
        "S-CAT-002-1",
        "unemployment_rate",
        found=lambda: chain("kpi:unemployment_rate"),
        expected="fact_labour_market_monthly, dbw_observations, bronze, 05_archive/gus_dbw",
    )

    def small_steps() -> list[tuple[str, str]]:
        steps = module().links(folder())
        if steps != sorted(set(steps)):
            raise ValueError("a step twice or not sorted")
        return [found for found in steps if not found[1].startswith(("kpi:kpi_", "file:v1/kpi/kpi_", "gold.fact_"))]

    cases.same(
        "S-CAT-002-1",
        "the steps, without those to facts and to eight of the KPIs",
        found=small_steps,
        expected=[
            ("bronze.dbw_items", "silver.dbw_items_clean"),
            ("bronze.dbw_observations", "silver.dbw_observations"),
            ("bronze.nbp_rates", "silver.nbp_clean"),
            ("gold.fact_labour_market_monthly", "kpi:unemployment_rate"),
            ("gold.fact_prices_annual", "kpi:draft"),
            ("gold_stage.build_nbp", "gold.dim_rate"),
            ("kpi:unemployment_rate", "file:v1/kpi/unemployment_rate/latest.json"),
            ("silver.dbw_items_clean", "meta.words"),
            ("silver.nbp_clean", "gold_stage.build_nbp"),
            ("source:gleif", "bronze.gleif_rejected"),
            ("source:gleif", "silver.gleif_names"),
            ("source:gus_dbw", "bronze.dbw_items"),
            ("source:gus_dbw", "bronze.dbw_observations"),
            ("source:nbp", "bronze.nbp_rates"),
        ],
    )
    cases.same(
        "S-CAT-002-1",
        "a fact is made from every source of its subject",
        found=lambda: [name for name, to in module().links(folder()) if to == "gold.fact_prices_annual"],
        expected=["gold_stage.build_nbp", "silver.dbw_observations", "silver.ecb_rates"],
    )
    cases.same(
        "S-CAT-002-2",
        "silver.dbw_observations, with a draft",
        found=lambda: used("silver.dbw_observations"),
        expected="12 facts, 10 KPIs, 9 files",
    )
    cases.same(
        "S-CAT-002-2",
        "12 facts, 9 KPIs, 9 files",
        found=lambda: module().used_by(
            "silver.dbw_observations", [found for found in module().links(folder()) if "kpi:draft" not in found]
        ),
        expected="12 facts, 9 KPIs, 9 files",
    )
    cases.same(
        "S-CAT-002-2",
        "the names, the nearest first",
        found=lambda: module().after("source:nbp", module().links(folder())),
        expected=[
            "bronze.nbp_rates",
            "silver.nbp_clean",
            "gold_stage.build_nbp",
            "gold.dim_rate",
            "gold.fact_prices_annual",
            "gold.fact_prices_monthly",
            "gold.fact_prices_quarterly",
            "kpi:draft",
        ],
    )
    cases.same(
        "S-CAT-002-2",
        "tables that are no facts",
        found=lambda: [used("bronze.nbp_rates"), used("source:gleif")],
        expected=["3 facts, 1 KPI, 3 tables", "2 tables"],
    )
    cases.same("S-CAT-002-3", "silver.x", found=lambda: used("silver.x"), expected="used by nothing")
    cases.same(
        "S-CAT-002-3",
        "a circle does not run for ever",
        found=lambda: module().after("a", [("a", "b"), ("b", "c"), ("c", "a")]),
        expected=["b", "c"],
    )
    with Store() as store:
        cases.same(
            "S-CAT-002-2",
            "the step writes them to meta.catalogue_link",
            found=lambda: step(store),
            expected=[[0, 0], ["n steps, written", "n steps, no change"], True],
        )

    cases.same(
        "S-CAT-002-1",
        "the table of every model",
        found=lambda: {path: name for path, name in module().models(folder()).items() if "/facts/" not in path},
        expected={
            f"{MODELS}/silver/nbp/nbp_clean.sql": "silver.nbp_clean",
            f"{MODELS}/silver/x.sql": "silver.x",
            f"{MODELS}/silver/dbw_items_clean.py": "silver.dbw_items_clean",
            f"{MODELS}/gold_stage/poc_build_nbp.sql": "gold_stage.build_nbp",
            f"{MODELS}/gold/poc_dim_rate.sql": "gold.dim_rate",
            f"{MODELS}/gold/dim_words.sql": "meta.words",
        },
    )

    def today() -> list[bool]:
        steps = module().links(ROOT)
        kinds = ("source:", "bronze.", "silver.", "gold_stage.", "gold.", "kpi:", "file:", "meta.")
        known = all(name.startswith(kinds) for found in steps for name in found)
        return [known, len(steps) > 500, ("silver.dbw_observations", "gold.fact_labour_market_monthly") in steps]

    cases.same("S-CAT-002-2", "the files of this repository", found=today, expected=[True, True, True])
    cases.same(
        "S-CAT-002-2",
        "the step in every build",
        found=lambda: step_line("warehouse/catalogue/steps.yaml", "catalogue.links"),
        expected="warehouse.catalogue.links:main, after: catalogue.entries",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
