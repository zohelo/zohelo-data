"""Scenario check of CAT-001: one list of everything that exists.

Written by the architect before the code. The names of warehouse/catalogue/entries.py and the columns of the table are
agreed in .assembly/agreed/warehouse/catalogue/entries.py. What the coder also has to know:

    entries()  Files are read below root (the repository when left out; a list <name> is every CSV file of
               warehouse/seed_rows/<name>/, or warehouse/seeds/<name>.csv), the state from _control/health.json with
               r2.storage_client() (from ingestion.common import r2).
      source     one per ingestion/sources/*.yaml, by its source_system. description: the one there. From the row of the
                 list source with this source_key: name_en, name_pl, publisher, link (its url); from the list licence by
                 its licence_key: terms (name), terms_link (url). state: the entry of the file health.json with this
                 source and the step "". details: "freshness" with those of
                 these four that are known, and no "freshness" without any: "released" (releases) and "late_after_days"
                 (longest_silence_days, a number) of the file of ingestion/register/ with this source_system;
                 "newest", the day of the newest last_good of its steps "landing.*" in health.json; "next_run" of the
                 entry with the step "".
      table      one per table of the catalog, in every group but those whose name begins with "zz_". name:
                 "gold.fact_prices_monthly"; name_en and name_pl are the name. description: that of the table in the
                 files *.yml below warehouse/models (under "models" by the alias, else the name; under "sources" by
                 the schema and the name of the table), blanks and line ends made one blank. A model of the folder
                 gold/gold_stage/silver stands in the group of that name; a file under the prefix poc_ without an
                 alias is found without the prefix. details: "rows", a number, from
                 current_snapshot().summary["total-records"] (0 without a snapshot; left out for the
                 list itself, which would never be unchanged); "row", the text after "One row per"
                 or "One" up to the first ".", ";" or ":" when the description begins so, as "one row per ..." or
                 "one ..."; "sources", in the order of the alphabet: for
                 gold.fact_<area>_<word> the source_system of all rows of gold.dim_indicator with this subject_area
                 whose frequencies ("|A|M|") hold the letter of the word (ops/gold_shape.yaml, subject_fact_frequencies,
                 always read from the repository); for every other table the sources whose settings name it in their
                 lists bronze, silver or gold.
                 A table of one source takes its state and publisher.
      column     one per column of these tables. name: "gold.fact_prices_monthly.value"; name_en and name_pl are the
                 last part. description: that of the column in the same files. details: "table", "type" ("number" for
                 int, long, float, double and decimal; "date"; "time" for timestamps; "yes or no"; "text" for all
                 else), "place" (1 for the first).
      dimension  one per row of the list dimension, name its dimension_key, with name_en and name_pl.
      measure    one per row of gold.dim_indicator that is not is_special. name: measure_key; name_en, name_pl (both
                 fall back to measure_name); unit: conformed_unit_key, or unit_key, as name_en of the list unit when
                 it is there; subject: domain_key; publisher, terms, terms_link, state of its source_system.
                 details: "source".
      kpi        one per row of the list kpi, name its kpi_key, with name_en, name_pl, definition_en as description,
                 name_en of its unit, subgroup_key as subject; publisher, terms, terms_link and state of the source
                 with the smallest priority in the list kpi_measure. details: "status" (the column of the list) and
                 "sources" in the order of priority.
      A missing table gold.dim_indicator, file health.json or description gives no error, only empty texts.
    written()  Compares all names but "written". The rows it answers have no "written".
    main()     Makes the group meta and the table when they are missing, before it asks entries(), so that the table
               stands in its own list. Then it writes only what written() answers, in one transaction: the rows with
               these keys go, the new ones come with "written" = now (the present time in UTC when left out). Without
               a change it writes nothing. It prints "<n> entries, <m> written, <k> removed" and answers 0. It asks for
               the store with r2.catalog().

warehouse/catalogue/steps.yaml: catalogue.entries: {run: "warehouse.catalogue.entries:main", after: gold.publish}
warehouse/catalogue/__init__.py holds one line that says what the folder is for.
"""

from __future__ import annotations

import contextlib
from datetime import date, datetime
import importlib
import io
import json
from pathlib import Path
from typing import Any
from unittest import mock

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists, series
from ops.proof.small_files import bucket
from ops.proof.step_line import step_line
from ops.proof.store import Store
from ops.proof.tables import tables

PROVES = ["warehouse/catalogue/entries.py", "warehouse/catalogue/steps.yaml"]
FACT = "gold.fact_prices_monthly"
TERMS = {"licence_key": "open", "name": "Open terms", "url": "https://x.pl/terms", "attribution_text": "Source: X"}
GUS = {"source_key": "gus", "name_pl": "Dane GUS", "name_en": "GUS data", "publisher": "Statistics Poland"}
NEXT = {"next_run": "2026-12-28T01:10Z"}
GOOD = {"last_good": "2026-12-24T12:58Z", "last_failed": "", "since": "", "reason": "", "run": "7"}
LATER = {"last_good": "2026-12-26T01:00Z"}
HEALTH = [
    {"source": "gus", "step": "", "state": "late", "next_run": "2026-12-28T01:10Z"} | GOOD,
    {"source": "gus", "step": "bronze.load", "state": "failed", "next_run": ""}
    | GOOD
    | {"last_good": "2026-12-26T01:00Z"},
    {"source": "gus", "step": "landing.extract", "state": "good", "next_run": ""} | GOOD,
]
WORDS = {
    "warehouse/models/gold/facts/_facts.yml": {
        "models": [
            {
                "name": "fact_prices_monthly",
                "description": "One value per indicator, area,\nmonth and source; written by a program.",
                "columns": [{"name": "value", "description": "published value"}],
            }
        ]
    },
    "warehouse/models/gold/_gold.yml": {"models": [{"name": "poc_dim_sex", "description": "The sexes."}]},
    "warehouse/models/bronze/gus.yml": {
        "sources": [
            {"name": "gus", "schema": "bronze", "tables": [{"name": "gus_rows", "description": "One row per line."}]}
        ]
    },
}


def folder(more: tuple[str, ...] = ()) -> Path:
    """The program files: one source, its lists and its descriptions."""
    return lists(
        {
            "kpi": [kpi(key, unit_key="persons") for key in ("core_inflation", *more)],
            "kpi_measure": [series("core_inflation", "nbp:B", 2), series("core_inflation", "gus:A", 1)],
            "source": [GUS | {"licence_key": "open", "url": "https://x.pl"}],
            "licence": [TERMS],
        },
        {
            "ingestion/register/a-001.yaml": {"id": "A-001", "source_system": "gus"}
            | {"releases": "weekly", "longest_silence_days": 21},
            "ingestion/register/a-002.yaml": {"id": "A-002", "source_system": None},
            "ingestion/sources/gus.yaml": {
                "source_system": "gus",
                "description": "Numbers of GUS",
                "bronze": ["bronze.gus_rows"],
                "gold": ["gold_stage.build_gus"],
            },
            "warehouse/seeds/dimension.csv": "dimension_key,name_en,name_pl,kind,standard\nsex,Sex,Płeć,conformed,X\n",
            **WORDS,
        },
    )


def held() -> dict[str, Any]:
    """The tables of the store."""
    indicator = {"measure_key": "gus:A:pct", "source_system": "gus", "measure_name": "Raw", "name_pl": "Stopa"}
    indicator |= {"name_en": None, "unit_key": "zz", "conformed_unit_key": "persons", "is_special": False}
    indicator |= {"subject_area": "prices", "frequencies": "|A|M|", "last_date": date(2026, 11, 1)}
    fact = {"date_key": date(2026, 11, 1), "value": 1.5, "source_system": "gus", "seen": datetime(2026, 12, 1)}
    return {
        FACT: [fact | {"is_total": True, "points": 3}] * 2,
        "gold.dim_sex": [{"sex_key": "F"}],
        "gold.dim_indicator": pa.Table.from_pylist(
            [
                indicator | {"domain_key": "economy.prices"},
                indicator
                | {"measure_key": "_U", "name_en": "Unknown", "is_special": True, "domain_key": "_U"}
                | {"subject_area": "_U", "frequencies": ""},
            ]
        ),
        "bronze.gus_rows": [{"line": "a"}],
        "zz_dev_1.trial": [{"line": "a"}],
    }


def listed(more: tuple[str, ...] = (), health: Any = HEALTH) -> dict[str, dict[str, Any]]:
    """The entries by key."""
    module = importlib.import_module("warehouse.catalogue.entries")
    files = {"_control/health.json": {"made": "x", "sources": health}} if health else {}
    with bucket(files), tables(held()) as catalog:
        found = module.entries(catalog, folder(more))
    if [row["key"] for row in found] != sorted(row["key"] for row in found):
        raise ValueError("not sorted by key")
    wrong = [row["key"] for row in found if set(row) != set(module.COLUMNS) - {"written"}]
    if wrong:
        raise ValueError(f"wrong names in {wrong}")
    return {row["key"]: row for row in found}


def said(key: str, health: Any = HEALTH) -> dict[str, Any]:
    """What one entry holds, without the empty names; "dates" belongs to CAT-004."""
    entry = listed(health=health)[key]
    more = json.loads(entry["details"])
    more.pop("dates", None)
    return {name: text for name, text in entry.items() if text and name not in ("key", "details")} | more


def column(name: str) -> str:
    """Type and meaning of a column."""
    entry = said(f"column:{name}")
    return f'{entry["type"]}, "{entry.get("description", "")}"'


def change(count: int, changed: int) -> str:
    """How many of the entries are written after a change of some."""
    module = importlib.import_module("warehouse.catalogue.entries")
    row = dict.fromkeys(module.COLUMNS, "")
    kept = [row | {"key": f"kpi:{n}", "name": str(n), "written": "2026-12-01T00:00:00Z"} for n in range(count)]
    new = [{name: text for name, text in entry.items() if name != "written"} for entry in kept[:-1]]
    for entry in new[:changed]:
        entry["description"] = "new words"
    rows, gone = module.written(kept, [*new, {k: "" for k in row if k != "written"} | {"key": "kpi:new"}])
    if gone != [f"kpi:{count - 1}"] or "kpi:new" not in [entry["key"] for entry in rows]:
        return f"gone {gone}"
    return f"{len(rows) - 1} written"


def steps(store: Store) -> list[Any]:
    """The step three times: the first time, without a change, and with one new KPI."""
    module = importlib.import_module("warehouse.catalogue.entries")
    store.put("silver.x", [{"a": 1}])
    out = io.StringIO()
    seen = []
    for now, more in (("2026-12-25", ()), ("2026-12-26", ()), ("2026-12-27", ("zz_new",))):
        with mock.patch.object(module, "ROOT", folder(more)), contextlib.redirect_stdout(out):
            code = module.main(f"{now}T03:42:00Z")
        rows = store.rows("meta.catalogue_entry")
        seen.append(code or sorted({row["written"][:10] for row in rows}))
        new = [row["key"] for row in rows if row["written"].startswith("2026-12-27")]
    names = {row["name"] for row in rows if row["kind"] == "table"}
    lines = [line.split(", ", 1)[1] for line in out.getvalue().strip().splitlines()]
    return [seen, new, sorted(names), len(rows) == len({row["key"] for row in rows}), lines[1:]]


def main() -> int:
    """All scenarios of CAT-001."""
    cases = Cases()

    def new_kpi() -> str:
        found = [entry for entry in listed(("zz_new",)).values() if entry["name"] == "core_inflation"]
        return f"{len(found)} entry, kind {found[0]['kind'].upper()}"

    cases.same("S-CAT-001-1", "core_inflation", found=new_kpi, expected="1 entry, kind KPI")
    source = {"publisher": "Statistics Poland", "terms": "Open terms", "terms_link": "https://x.pl/terms"}
    source |= {"state": "late"}
    cases.same(
        "S-CAT-001-1",
        "names, unit, subject, publisher and state of the KPI",
        found=lambda: said("kpi:core_inflation"),
        expected={"kind": "kpi", "name": "core_inflation", "name_en": "Name of core_inflation", "unit": "persons"}
        | {"name_pl": "Nazwa core_inflation", "description": "What core_inflation means."}
        | {"subject": "economy.prices.consumer_prices", "status": "draft", "sources": ["gus", "nbp"]}
        | source,
    )
    cases.same(
        "S-CAT-001-1",
        "the source",
        found=lambda: said("source:gus"),
        expected={"kind": "source", "name": "gus", "name_en": "GUS data", "name_pl": "Dane GUS", "link": "https://x.pl"}
        | {"description": "Numbers of GUS"}
        | {"freshness": {"released": "weekly", "late_after_days": 21, "newest": "2026-12-24"} | NEXT}
        | source,
    )
    cases.same(
        "S-CAT-001-1",
        "a measure and a dimension",
        found=lambda: (said("measure:gus:A:pct"), said("dimension:sex"), "measure:_U" in listed()),
        expected=(
            {"kind": "measure", "name": "gus:A:pct", "name_en": "Raw", "name_pl": "Stopa", "unit": "persons"}
            | {"subject": "economy.prices", "source": "gus"}
            | source,
            {"kind": "dimension", "name": "sex", "name_en": "Sex", "name_pl": "Płeć"},
            False,
        ),
    )
    cases.same(
        "S-CAT-001-1",
        "a source and a KPI whose state is not known",
        found=lambda: (
            [listed(health=None)[key]["state"] for key in ("source:gus", "kpi:core_inflation")]
            + [said("source:gus", None)["freshness"]]
        ),
        expected=["", "", {"released": "weekly", "late_after_days": 21}],
    )
    cases.same(
        "S-CAT-001-2",
        "fact_prices_monthly.value",
        found=lambda: column(f"{FACT}.value"),
        expected='number, "published value"',
    )
    cases.same(
        "S-CAT-001-2",
        "the other types",
        found=lambda: [
            said(f"column:{FACT}.{name}")["type"]
            for name in ("date_key", "source_system", "seen", "is_total", "points")
        ],
        expected=["date", "text", "time", "yes or no", "number"],
    )
    cases.same(
        "S-CAT-001-2",
        "the entry of the column",
        found=lambda: said(f"column:{FACT}.value"),
        expected={"kind": "column", "name": f"{FACT}.value", "name_en": "value", "name_pl": "value", "place": 2}
        | {"description": "published value", "table": FACT, "type": "number"},
    )
    cases.same("S-CAT-001-3", "4,000 entries, 3 changed", found=lambda: change(4000, 3), expected="3 written")
    with Store() as store:
        cases.same(
            "S-CAT-001-3",
            "three builds, the last with a new KPI",
            found=lambda: steps(store),
            expected=[
                [["2026-12-25"], ["2026-12-25"], ["2026-12-25", "2026-12-27"]],
                ["kpi:zz_new"],
                ["meta.catalogue_entry", "silver.x"],
                True,
                ["0 written, 0 removed", "1 written, 0 removed"],
            ],
        )

    def compared() -> str:
        store_has = {name for name in held() if not name.startswith("zz_")}
        list_has = {entry["name"] for entry in listed().values() if entry["kind"] == "table"}
        return f"{len(store_has - list_has)} missing, {len(list_has - store_has)} too many"

    cases.same("S-CAT-001-4", "tables", found=compared, expected="0 missing, 0 too many")
    cases.same(
        "S-CAT-001-4",
        "what the list says about tables",
        found=lambda: [said(f"table:{name}") for name in (FACT, "bronze.gus_rows", "gold.dim_sex")],
        expected=[
            {"kind": "table", "name": FACT, "name_en": FACT, "name_pl": FACT, "rows": 2}
            | {"sources": ["gus"], "state": "late", "publisher": "Statistics Poland"}
            | {"description": "One value per indicator, area, month and source; written by a program."}
            | {"row": "one value per indicator, area, month and source"},
            dict.fromkeys(("name", "name_en", "name_pl"), "bronze.gus_rows")
            | {"kind": "table", "description": "One row per line.", "row": "one row per line", "rows": 1}
            | {"sources": ["gus"], "state": "late", "publisher": "Statistics Poland"},
            dict.fromkeys(("name", "name_en", "name_pl"), "gold.dim_sex")
            | {"kind": "table", "description": "The sexes.", "rows": 1, "sources": []},
        ],
    )
    cases.same(
        "S-CAT-001-4",
        "the step in every build",
        found=lambda: step_line("warehouse/catalogue/steps.yaml", "catalogue.entries").split(",")[0],
        expected="warehouse.catalogue.entries:main",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
