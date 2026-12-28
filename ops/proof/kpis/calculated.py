"""Scenario check of KPI-007: calculated measures.

Written by the architect before the code. The names of warehouse/kpi_rules/calculated.py are agreed in
.assembly/agreed/warehouse/kpi_rules/calculated.py. What the coder also has to know:

    One entry of warehouse/kpi_rules/calculated.yaml:
        real_wage_growth:
          formula: wages / prices        names of inputs, numbers, + - * / and brackets
          result: change                 change: (formula - 1) * 100, share: formula * 100, value: the formula itself
          unit: pct                      a unit_key
          frequency: M                   the frequency of the inputs and of the values
          inputs:
            wages: {fact: fact_labour_market_monthly, measures: ["gus_dbw:376_2_184_1:184"]}
            prices: {fact: fact_prices_monthly, measures: ["gus_dbw:305_739_5_1:5", "gus_dbw:305_1722_5_1:5"]}
    measures are values of measure_key, all of one source (the text before the first ":"); for an area and a period the
    first one that has a value counts. The second entry is real_interest_rate: "rate - (prices - 100)", result value,
    with
    rate from fact_external_financial_monthly, nbp_interest_rates:ref, and the same prices.

    sql() gives one dbt model that uses only {{ config(materialized='table') }} and {{ ref('<model>') }}: the facts
    above
    and poc_dim_series. Of a fact it takes the rows of the measures, with the frequency of the entry, geography_key
    other
    than '_X' and a series with is_total in poc_dim_series (series_key). A row stands for each KPI, area and period for
    which at least one input has a value:
        kpi_key, geography_key, date_key, frequency, value, unit_key, source_system ('calculated'), reason
    value is null where an input is missing or the result is no number, and reason says "no value: prices missing" ("no
    value: rate, prices missing" in the order of the inputs), "no value: division by zero", or is '' when there is a
    value.
    value() uses the same words. The first line of the text is
        -- Written by python -m warehouse.kpi_rules.calculated from calculated.yaml. Do not change it by hand.

    calculated_source.yaml is finished (KPI-017); its parts:
        text: {en: "calculated from: {names}", pl: "obliczono z: {names}"}
        count: {en: "calculated from {count} sources", pl: "obliczono z {count} źródeł"}
        names: {GUS: {en: Statistics Poland, pl: GUS}, ...}    a publisher without a line keeps its name
        terms: [{name: restricted, when: {commercial_ok: "false"}}, ..., {name: open, when: {}}]    the strictest first;
               the terms of a source belong to the first line whose columns and values under "when" its row has
    root/warehouse/seed_rows/source/*.csv: source_key, publisher, licence_key and more; the text before the first ":" of
    a measure is the source_key. root/warehouse/seed_rows/licence/*.csv: licence_key, commercial_ok, share_alike and
    more. {names} lists each publisher once, in the order of the inputs, with ", " between them; page()["source"] is
    text with these names, page()["sources"] is count in English.
    page()["terms"] is the key of terms (licence_key) of the first input among those with the strictest terms, by the
    order
    in calculated_source.yaml; the licence of a source stands in warehouse/seed_rows/source.

    Texts of check_pull_request(root):
        "<kpi>: <name> is no input"                          a name in the formula without an input
        "<kpi>: the formula does not use <name>"             an input that the formula does not name
        "<kpi>: <name> mixes sources"
        "calculated.sql differs from calculated.yaml: run python -m warehouse.kpi_rules.calculated"
    main() writes calculated.sql.

warehouse/models/gold_stage/kpi/_calculated.yml describes the model calculated with all columns and has
"config: {meta: {rows_at_most: 1000000}}".
"""

from __future__ import annotations

from datetime import date
import importlib
from pathlib import Path
import re
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.lists import lists

PROVES = [
    "warehouse/kpi_rules/calculated.yaml",
    "warehouse/kpi_rules/calculated.py",
    "warehouse/models/gold_stage/kpi/calculated.sql",
    "warehouse/models/gold_stage/kpi/_calculated.yml",
]
ROOT = Path(__file__).resolve().parents[3]
MODEL = "warehouse/models/gold_stage/kpi/calculated.sql"
RULES = "warehouse/kpi_rules"
WAGES = {"fact": "fact_labour", "measures": ["gus_dbw:wages"]}
PRICES = {"fact": "fact_prices", "measures": ["gus_dbw:old", "gus_dbw:new"]}
RATE = {"fact": "fact_money", "measures": ["nbp_interest_rates:ref"]}
LIST: dict[str, Any] = {
    "real_wages": {"formula": "wages / prices", "result": "change", "inputs": {"wages": WAGES, "prices": PRICES}},
    "balance": {
        "formula": "deficit / gdp",
        "result": "share",
        "inputs": {
            "deficit": {"fact": "fact_state", "measures": ["eurostat:deficit"]},
            "gdp": {"fact": "fact_state", "measures": ["eurostat:gdp"]},
        },
    },
    "real_rate": {"formula": "rate - (prices - 100)", "result": "value", "inputs": {"rate": RATE, "prices": PRICES}},
}
COLUMNS = ["kpi_key", "geography_key", "date_key", "frequency", "value", "unit_key", "source_system", "reason"]


def module() -> Any:
    """The program."""
    return importlib.import_module("warehouse.kpi_rules.calculated")


def small(**changed: Any) -> Path:
    """A folder with three calculated measures; changed replaces parts of real_wages."""
    held = {key: {"unit": "pct", "frequency": "M"} | entry for key, entry in LIST.items()}
    held["real_wages"] = held["real_wages"] | changed
    source = (ROOT / RULES / "calculated_source.yaml").read_text(encoding="utf-8")
    root = lists({}, {f"{RULES}/calculated.yaml": held, f"{RULES}/calculated_source.yaml": source})
    for name in ("licence", "source"):
        path = root / "warehouse/seed_rows" / name
        path.mkdir(parents=True, exist_ok=True)
        for file in (ROOT / "warehouse/seed_rows" / name).glob("*.csv"):
            (path / file.name).write_bytes(file.read_bytes())
    return root


def told(kpi: str, **inputs: float | None) -> str:
    """The value with one decimal, or the reason."""
    found = module().value(kpi, inputs, small())
    return str(found["reason"]) if found["value"] is None else f"{found['value']:.1f}{found['reason']}"


NOV, OCT = date(2026, 11, 1), date(2026, 10, 1)
FACTS = {
    "fact_labour": [
        ("wages", "PL", OCT, "M", "gus_dbw:wages", 108.0),
        ("wages", "PL", NOV, "M", "gus_dbw:wages", 107.0),
        ("wages2", "TERC:02", OCT, "M", "gus_dbw:wages", 110.0),
        ("women", "PL", OCT, "M", "gus_dbw:wages", 500.0),
        ("unknown", "_X", OCT, "M", "gus_dbw:wages", 100.0),
        ("wages", "PL", date(2026, 9, 1), "Q", "gus_dbw:wages", 100.0),
    ],
    "fact_prices": [
        ("prices", "PL", OCT, "M", "gus_dbw:old", 103.0),
        ("prices", "PL", OCT, "M", "gus_dbw:new", 200.0),
        ("prices", "TERC:02", OCT, "M", "gus_dbw:old", 0.0),
        ("prices", "PL", date(2026, 8, 1), "M", "gus_dbw:new", 104.0),
        ("prices", "PL", date(2026, 7, 1), "M", "gus_dbw:other", 104.0),
    ],
    "fact_money": [("rate", "PL", OCT, "M", "nbp_interest_rates:ref", 5.75)],
    "fact_state": [
        ("deficit", "PL", OCT, "M", "eurostat:deficit", 100.0),
        ("gdp", "PL", OCT, "M", "eurostat:gdp", 4000.0),
    ],
}


def built() -> tuple[list[str], list[tuple[Any, ...]]]:
    """The columns and rows the model gives for the small tables above."""
    import duckdb

    text = module().sql(small())
    text = re.sub(r"\{\{\s*config\(materialized='table'\)\s*\}\}", "", text)
    text = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", text)
    db = duckdb.connect()
    db.execute("create table poc_dim_series (series_key varchar, is_total boolean)")
    for name, rows in FACTS.items():
        db.execute(
            f"create table {name} (series_key varchar, geography_key varchar, date_key date, frequency varchar, "
            "measure_key varchar, value double)"
        )
        db.executemany(f"insert into {name} values (?, ?, ?, ?, ?, ?)", rows)
    for key in sorted({row[0] for rows in FACTS.values() for row in rows}):
        db.execute("insert into poc_dim_series values (?, ?)", [key, key != "women"])
    found = db.execute(text)
    return [column[0] for column in found.description], found.fetchall()


def rows(kpi: str) -> list[str]:
    """The rows of one KPI in short: area, month, value or reason."""
    columns, found = built()
    held = [dict(zip(columns, row, strict=True)) for row in found]
    return sorted(
        f"{r['geography_key']} {r['date_key']:%Y-%m} "
        + (r["reason"] if r["value"] is None else f"{r['value']:.1f}{r['reason']}")
        for r in held
        if r["kpi_key"] == kpi
    )


def faults(**changed: Any) -> list[str]:
    """What the check of a pull request says after calculated.sql was written from the list."""
    root = small(**changed)
    path = root / MODEL
    path.parent.mkdir(parents=True)
    path.write_text(module().sql(root), encoding="utf-8")
    return list(module().check_pull_request(root))


def differs() -> list[str]:
    """The same after somebody changed calculated.sql by hand."""
    root = small()
    (root / MODEL).parent.mkdir(parents=True)
    (root / MODEL).write_text(module().sql(root) + "-- by hand\n", encoding="utf-8")
    return list(module().check_pull_request(root))


def written() -> bool:
    """main() writes the file."""
    from unittest import mock

    root = small()
    (root / MODEL).parent.mkdir(parents=True)
    with mock.patch.object(module(), "ROOT", root):
        module().main()
    return (root / MODEL).read_text(encoding="utf-8") == module().sql(root)


def real() -> dict[str, Any]:
    """The two measures of the list as it is, without their units."""
    held = module().measures()
    return {
        key: (held[key]["formula"], held[key]["result"], held[key]["unit"], held[key]["frequency"], held[key]["inputs"])
        for key in ("real_wage_growth", "real_interest_rate")
    }


def main() -> int:
    """All scenarios of KPI-007."""
    cases = Cases()
    cases.same(
        "S-KPI-007-1", "108.0 / 103.0", found=lambda: told("real_wages", wages=108.0, prices=103.0), expected="4.9"
    )
    cases.same(
        "S-KPI-007-1",
        "in the table: the same area and period, totals only, the first series that has a value",
        found=lambda: [row for row in rows("real_wages") if "2026-10" in row],
        expected=["PL 2026-10 4.9", "TERC:02 2026-10 no value: division by zero"],
    )
    prices = {"fact": "fact_prices_monthly", "measures": ["gus_dbw:305_739_5_1:5", "gus_dbw:305_1722_5_1:5"]}
    wages = {"fact": "fact_labour_market_monthly", "measures": ["gus_dbw:376_2_184_1:184"]}
    rate = {"fact": "fact_external_financial_monthly", "measures": ["nbp_interest_rates:ref"]}
    cases.same(
        "S-KPI-007-1",
        "the list as it is",
        found=real,
        expected={
            "real_wage_growth": ("wages / prices", "change", "pct", "M", {"wages": wages, "prices": prices}),
            "real_interest_rate": ("rate - (prices - 100)", "value", "pct", "M", {"rate": rate, "prices": prices}),
        },
    )
    cases.same("S-KPI-007-2", "100 / 4000", found=lambda: told("balance", deficit=100, gdp=4000), expected="2.5")
    cases.same("S-KPI-007-2", "in the table", found=lambda: rows("balance"), expected=["PL 2026-10 2.5"])
    cases.same(
        "S-KPI-007-2",
        "a formula that is a value itself",
        found=lambda: (told("real_rate", rate=5.75, prices=102.5), [r for r in rows("real_rate") if "2026-10" in r]),
        expected=("3.2", ["PL 2026-10 2.8", "TERC:02 2026-10 no value: rate missing"]),
    )
    cases.same(
        "S-KPI-007-2",
        "a GDP of 0",
        found=lambda: told("balance", deficit=100, gdp=0),
        expected="no value: division by zero",
    )
    cases.same(
        "S-KPI-007-3",
        "no prices for 2026-11",
        found=lambda: (told("real_wages", wages=107.0, prices=None), [r for r in rows("real_wages") if "2026-11" in r]),
        expected=("no value: prices missing", ["PL 2026-11 no value: prices missing"]),
    )
    cases.same(
        "S-KPI-007-3",
        "other missing inputs",
        found=lambda: (told("real_wages"), [r for r in rows("real_wages") if "2026-1" not in r]),
        expected=("no value: wages, prices missing", ["PL 2026-08 no value: wages missing"]),
    )

    def page(kpi: str, *keys: str) -> Any:
        found = module().page(kpi, small())
        return tuple(found[key] for key in keys)

    def short(kpi: str) -> str:
        formula, count = page(kpi, "formula", "count")
        return f'"{formula}", {count}'

    cases.same("S-KPI-007-4", "real_wages", found=lambda: short("real_wages"), expected='"wages / prices", 2 inputs')
    cases.same(
        "S-KPI-007-4",
        "inputs, source and terms",
        found=lambda: page("real_rate", "inputs", "source", "sources", "terms"),
        expected=(
            ["rate", "prices"],
            {"en": "calculated from: NBP, Statistics Poland", "pl": "obliczono z: NBP, GUS"},
            "calculated from 2 sources",
            "unresolved",
        ),
    )
    cases.same(
        "S-KPI-007-4",
        "one source, open terms",
        found=lambda: page("balance", "source", "terms"),
        expected=({"en": "calculated from: Eurostat", "pl": "obliczono z: Eurostat"}, "eurostat_reuse"),
    )
    cases.same(
        "S-KPI-007-4",
        "the columns, the unit and the source of the table",
        found=lambda: (built()[0], {(row[3], row[5], row[6]) for row in built()[1]}),
        expected=(COLUMNS, {("M", "pct", "calculated")}),
    )
    cases.same(
        "S-KPI-007-4",
        "the first line of calculated.sql",
        found=lambda: module().sql(small()).splitlines()[0],
        expected="-- Written by python -m warehouse.kpi_rules.calculated from calculated.yaml. "
        "Do not change it by hand.",
    )
    cases.same(
        "S-KPI-007-4",
        "calculated.sql is written from the list",
        found=lambda: (faults(), written(), differs()),
        expected=(
            [],
            True,
            ["calculated.sql differs from calculated.yaml: run python -m warehouse.kpi_rules.calculated"],
        ),
    )
    cases.same(
        "S-KPI-007-4",
        "faults of the list",
        found=lambda: (
            faults(formula="wages / price"),
            faults(inputs={"wages": WAGES, "prices": PRICES | {"measures": ["gus_dbw:old", "eurostat:new"]}}),
        ),
        expected=(
            ["real_wages: price is no input", "real_wages: the formula does not use prices"],
            ["real_wages: prices mixes sources"],
        ),
    )
    cases.same("S-KPI-007-4", "the repository as it is", found=lambda: module().check_pull_request(ROOT), expected=[])

    def described() -> Any:
        body = yaml.safe_load((ROOT / MODEL).with_name("_calculated.yml").read_text(encoding="utf-8"))["models"][0]
        columns = [column["name"] for column in body["columns"]]
        return body["name"], body["config"]["meta"]["rows_at_most"], columns

    cases.same("S-KPI-007-4", "the description", found=described, expected=("calculated", 1000000, COLUMNS))
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
