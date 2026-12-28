"""Scenario check of CLEAN-005: one list of codes for missing and uncertain values.

Written by the architect before the code. The list waits as a finished file, warehouse/clean_rules/value_codes.csv,
taken on 27 December 2026 by script from the publishers:

    eurostat   the code lists OBS_STATUS and CONF_STATUS of ec.europa.eu/eurostat/api/dissemination/sdmx/3.0; the files
               write both together, for example "p" or "@C" or "u@C"; the old sign "c" for confidential
    gus_dbw    the dictionaries no-value, confidentionality and flag of api-dbw.stat.gov.pl/api/1.1.0
    gus_bdl    bdl.stat.gov.pl/api/v1/attributes, by number (API) and by sign (files of the web page)

The names and the words are agreed in .assembly/agreed/warehouse/clean_rules/value_codes.py and
.assembly/agreed/warehouse/macros/rules/cleaning/value_codes.sql. What it relies on: OPER-030 asks the macro before a
table is replaced, LOAD-013 the function before the part of a file is accepted.
"""

from __future__ import annotations

from collections.abc import Callable
import csv
import importlib
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

import duckdb
import yaml

from ops.proof.cases import Cases
from ops.proof.models import Models, once
from ops.proof.store import Store

PROVES = ["warehouse/clean_rules/value_codes.py", "warehouse/macros/rules/cleaning/value_codes.sql"]
LIST = "clean_rules/value_codes.csv"
FOUND = [Path(place) / LIST for place in ("warehouse", ".assembly/proof/warehouse")]
OLD = "select 'old' as area, 1 as year, 1.0 as value, null::varchar as flag"
CODES = {"source": "eurostat", "columns": ["flag"], "value": "value", "example": ["area", "year"]}
ROWS = (
    "select 'A' || lpad(i::varchar, 2, '0') as area, 2024 as year, {value} as value, {flag} as flag from range(20) t(i)"
)
MODELS = {
    "unknown": ROWS.format(value="1.5", flag="case when i in (3, 5) then 'q' when i = 4 then 'zz' else 'p' end"),
    "empty": ROWS.format(value="case when i < 12 then null else 1.5 end", flag="case when i > 15 then 'p' end"),
    "known": ROWS.format(value="case when i < 2 then null else 1.5 end", flag="case when i < 2 then '@C' else 'b' end"),
    "undescribed": ROWS.format(value="1.5", flag="'q'"),
}


def rule() -> Any:
    """The rule."""
    return importlib.import_module("warehouse.clean_rules.value_codes")


def listed() -> str:
    """The list, in its place or where it waits."""
    return next(path for path in FOUND if path.exists()).read_text(encoding="utf-8")


def secret() -> str:
    """Secret values: no number is given, and a 0 is none."""
    ends = [rule().read("eurostat", value, code) for value in (None, 0.0) for code in ("c", "@C")]
    return "secret, no value" if set(ends) == {(None, "secret")} else str(ends)


def normal() -> str:
    """Numbers without a code, and with a sign that says nothing about the value."""
    ends = [rule().read("eurostat", 5.75, code) for code in (None, "", "b")] + [rule().read("eurostat", 0.0, None)]
    good = ends == [(5.75, "normal")] * 3 + [(0.0, "normal")]
    return "normal" if good else str(ends)


def refused(code: str) -> str:
    """A code that is not in the list is an error."""
    try:
        return str(rule().look_up("gus_dbw", code))
    except rule().UnknownCodeError as fault:
        return str(fault)


def whole_list() -> str:
    """Every line of the list is looked up as it is written."""
    rows = list(csv.DictReader(listed().splitlines()))
    wrong = [r for r in rows if rule().look_up(r["source_system"], r["publisher_code"]) != (r["code"] or "normal")]
    return f"{len(wrong)} of {len(rows)} wrong"


def part(table: str, columns: str) -> str:
    """The answer about the part of one file whose original has these columns."""
    with tempfile.TemporaryDirectory() as home:
        new, original = Path(home) / "new.parquet", Path(home) / "original.parquet"
        duckdb.sql("select 1 as value").write_parquet(str(new))
        duckdb.sql(f"select {columns} from range(4) t(i)").write_parquet(str(original))
        return rule().before_replace(table, new, [original])


def dbw(missing: str) -> str:
    """The answer about a file of dbw_observations with these texts as reasons for no value."""
    return part(
        "silver.dbw_observations",
        f"'7_1_2' as entity_id, (280 + i)::varchar as id_okres, {missing} as id_brak_wartosci, '43' as id_tajnosci,"
        " null::varchar as id_flaga, '1,5' as wartosc",
    )


def one_file() -> str:
    """The part of a file with the code q."""
    answer = dbw("case when i > 1 then 'q' else '253' end")
    good = answer == "no: unknown code q in gus_dbw: 2 rows, for example 7_1_2, 282"
    return "refused, old part kept" if good else answer


def described(*names: str) -> str:
    """The description of these tables."""
    models = [{"name": name, "config": {"meta": {"value_codes": CODES}}} for name in names]
    return yaml.safe_dump({"version": 2, "models": models}, sort_keys=False)


def build(store: Store) -> Callable[[str], str]:
    """Builds the tables twice, the second time with the rule: how each ended."""
    old = {f"silver/{name}.sql": OLD for name in MODELS}
    with Models(old, files={LIST: listed()}, rules=["cleaning/value_codes.sql"]) as project:
        project.build()
        for name, text in MODELS.items():
            project.write(f"models/silver/{name}.sql", text)
        project.write("models/silver/_x.yml", described("unknown", "empty", "known"))
        printed = project.build(fails=True)

    def end(name: str) -> str:
        rows = store.rows(f"silver.{name}")
        kept = "old content" if len(rows) == 1 else f"{len(rows)} rows"
        reason = Models.why(printed, name)
        return kept if reason is None else f"{kept}, stopped: {reason}"

    return end


def reported() -> str:
    """The report after a build, for a store with two described tables and a third without a description."""
    with tempfile.TemporaryDirectory() as home, duckdb.connect() as db:
        folder = Path(home) / "warehouse/models/silver"
        folder.mkdir(parents=True)
        (folder / "_x.yml").write_text(described("empty", "known", "not_there"), encoding="utf-8")
        place = Path(home) / "warehouse" / LIST
        place.parent.mkdir(parents=True)
        place.write_text(listed(), encoding="utf-8")
        db.execute("create schema silver")
        for name in ("empty", "known", "undescribed"):
            db.execute(f"create table silver.{name} as {MODELS[name]}")
        with mock.patch.object(rule(), "ROOT", Path(home)):
            texts = list(rule().after_build(db))
    return "reported: 12" if texts == ["silver.empty (eurostat): 12 empty values without a code"] else str(texts)


def main() -> int:
    """All scenarios of CLEAN-005."""
    cases = Cases()
    cases.same("S-CLEAN-005-1", "eurostat, p", found=lambda: rule().look_up("eurostat", "p"), expected="provisional")
    cases.same("S-CLEAN-005-1", "all lines", found=whole_list, expected="0 of 237 wrong")
    for source, code, expected in (
        ("eurostat", "u@C", "secret"),
        ("eurostat", "ep", "estimated"),
        ("eurostat", "m", "not_applicable"),
        ("gus_bdl", "x", "secret"),
        ("gus_bdl", "4", "secret"),
        ("gus_bdl", "n", "missing"),
        ("gus_dbw", "31", "provisional"),
        ("gus_dbw", "253", "normal"),
    ):
        words = f"{source}, {code}"
        cases.same("S-CLEAN-005-1", words, found=lambda s=source, c=code: rule().look_up(s, c), expected=expected)
    cases.same(
        "S-CLEAN-005-1",
        "a number under a provisional code",
        found=lambda: rule().read("eurostat", 1.2, "p"),
        expected=(1.2, "provisional"),
    )
    cases.same("S-CLEAN-005-2", "eurostat, c", found=secret, expected="secret, no value")
    cases.same(
        "S-CLEAN-005-2",
        "a number other than 0 under a secret code",
        found=lambda: rule().read("gus_dbw", 7.5, "38"),
        expected=(7.5, "secret"),
    )
    cases.same("S-CLEAN-005-3", "5.75, no code", found=normal, expected="normal")
    with Store() as store:
        built = once(lambda: build(store))
        cases.same(
            "S-CLEAN-005-4",
            "two unknown codes in a table of dbt",
            found=lambda: built()("unknown"),
            expected="old content, stopped: unknown code q in eurostat: 2 rows, for example A03, 2024; "
            "unknown code zz in eurostat: 1 rows, for example A04, 2024",
        )
        cases.same("S-CLEAN-005-4", "only known codes", found=lambda: built()("known"), expected="20 rows")
        cases.same("S-CLEAN-005-4", "no description", found=lambda: built()("undescribed"), expected="20 rows")
        cases.same("S-CLEAN-005-5", "the table is built", found=lambda: built()("empty"), expected="20 rows")
    cases.same(
        "S-CLEAN-005-4",
        "gus_dbw, q",
        found=lambda: f"stopped: {refused('q')}",
        expected="stopped: unknown code q in gus_dbw",
    )
    cases.same("S-CLEAN-005-5", "12 empty, no code", found=reported, expected="reported: 12")
    file = "S-CLEAN-005-6"
    cases.same(file, "1 file of gus_dbw", found=one_file, expected="refused, old part kept")
    cases.same(file, "known codes", found=lambda: dbw("case when i > 1 then '38' end"), expected="yes")
    cases.same(
        file,
        "a file of Eurostat",
        found=lambda: part(
            "silver.eurostat_observations",
            "'nama' as dataset_id, 'A,PL' as series_key, 2020 + i as period_key, ':' as value_text,"
            " case when i = 1 then 'p' when i = 2 then '?' end as status_code",
        ),
        expected="no: unknown code ? in eurostat: 1 rows, for example nama, A,PL, 2022",
    )
    cases.same(file, "a table of gold", found=lambda: part("gold.fact_population_annual", "1 as a"), expected="yes")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
