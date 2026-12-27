"""Scenario check of QUAL-009: two checks read the new tables of companies.

Written by the architect before the code. Both files keep their names, the columns of their answer and their question;
only the tables of Gold change. What the coder also has to know:

warehouse/tests/esef_issuer_period_values_differ.sql, severity warn as today
    reads   fact_regulatory_filing (filing_key 'xbrl_filings:<fxo_id>', channel 'ESEF', lei, period_end) and
            fact_regulatory_filing_item (filing_key, concept, period_start, period_end, unit_code, value, value_order,
            values_differ), both with ref(). The old table esef_financial_fact left rows out that the new one keeps.
            The check leaves them out itself:
              - a value whose period_end is not the period_end of its filing (the year before, for comparison);
              - a value reported with two numbers in one filing (values_differ);
              - every value of a filing, concept and unit for which several periods with another period_start end on the
                period_end of the filing; a value with values_differ counts here too.
            fxo_ids are the numbers of the filings without 'xbrl_filings:', in the order of the alphabet.
warehouse/tests/companies_house_poland_origin_complete.sql
            Only the last of the four checks changes: "gold rows = silver rows" counts the rows of dim_organisation with
            is_current whose register_numbers holds a British number, '%|GB-COH:%' (a text such as
            '|GB-COH:01234567|KNF:ae1|', empty for most; a company with an LEI has another organisation_key).

The check runs the two files with DuckDB, with small tables in the place of ref() and source().
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import duckdb
from jinja2 import Environment
import pyarrow as pa

from ops.proof.cases import Cases

ESEF = "warehouse/tests/esef_issuer_period_values_differ.sql"
HOUSE = "warehouse/tests/companies_house_poland_origin_complete.sql"
PROVES = [ESEF, HOUSE]
ROOT = Path(__file__).resolve().parents[3]

# The two checks before the change.
OLD_ESEF = """
select lei, concept, period_start, period_end, unit_code, count(*) as filings, count(distinct value) as values_distinct,
    min(value) as value_min, max(value) as value_max, string_agg(fxo_id, ',' order by fxo_id) as fxo_ids
from {{ ref('esef_financial_fact') }}
group by lei, concept, period_start, period_end, unit_code having count(distinct value) > 1"""
OLD_HOUSE = """
with silver as (select * from {{ source('companies_house_silver', 'companies_house_poland_origin') }}),
bronze as (select * from {{ source('companies_house', 'companies_house_companies') }}),
checks as (
    select 'silver rows = bronze rows of origin POLAND' as check_name, (select count(*) from silver) as found,
        (select count(*) from bronze where trim(country_of_origin) = 'POLAND') as expected
    union all select 'silver rows not from the bronze file',
        (select count(*) from silver where raw_sha256 not in (select b.raw_sha256 from bronze as b)), 0
    union all select 'silver company numbers repeated or null',
        (select count(*) - count(distinct company_number) + count(*) filter (where company_number is null)
            from silver), 0
    union all select 'gold rows = silver rows', (select count(*) from {{ ref('company_uk_poland_origin') }}),
        (select count(*) from silver))
select check_name, found, expected from checks where found <> expected"""

FACT = {"fxo_id": pa.string(), "lei": pa.string(), "concept": pa.string(), "period_start": pa.date32()}
FACT |= {"period_end": pa.date32(), "unit_code": pa.string(), "value": pa.float64()}
ITEM = {"filing_key": pa.string()} | {name: FACT[name] for name in FACT if name not in ("fxo_id", "lei")}
ITEM |= {"value_order": pa.int32(), "values_differ": pa.bool_(), "values_reported": pa.int64()}
FILING = {"filing_key": pa.string(), "channel": pa.string(), "lei": pa.string(), "period_end": pa.date32()}
COMPANY = {"company_number": pa.string(), "raw_sha256": pa.string(), "country_of_origin": pa.string()}
ORGANISATION = {"organisation_key": pa.string(), "register_numbers": pa.string(), "is_current": pa.bool_()}
END = date(2024, 12, 31)


def run(sql: str, lake: dict[str, pa.Table]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The rows a check answers, sorted, and its settings."""
    settings: dict[str, Any] = {}
    text = (
        Environment(autoescape=False)
        .from_string(sql)
        .render(config=lambda **more: settings.update(more) or "", ref=lambda name: name, source=lambda _, name: name)
    )
    with duckdb.connect() as base:
        for name, table in lake.items():
            base.register(name, table)
        rows = base.sql(text).to_arrow_table().to_pylist()
    return sorted(rows, key=str), settings


def file(path: str) -> str:
    """The text of the check as it is now."""
    return (ROOT / path).read_text(encoding="utf-8")


def table(columns: dict[str, pa.DataType], rows: list[dict[str, Any]]) -> pa.Table:
    """A table with these columns; what a row leaves out is empty."""
    return pa.Table.from_pylist(rows, schema=pa.schema(list(columns.items())))


def value(filing: str, lei: str, *numbers: float, **more: Any) -> dict[str, Any]:
    """One value of a yearly report for 2024; two numbers when the report states it twice."""
    row = {"fxo_id": filing, "lei": lei, "concept": "ifrs-full:Revenue", "unit_code": "iso4217:PLN", "numbers": numbers}
    return row | {"period_start": date(2024, 1, 1), "period_end": END} | more


# A: two language versions with other numbers. B: the same number twice. G: three filings. Every other issuer has one
# reason to be left out.
STATED = [value("A-en", "A", 100), value("A-pl", "A", 110), value("B-en", "B", 7), value("B-pl", "B", 7)]
STATED += [value("A-en", "A", 5, concept="ifrs-full:ProfitLoss"), value("A-pl", "A", 5, unit_code="iso4217:EUR")]
LAST_YEAR = {"period_start": date(2023, 1, 1), "period_end": date(2023, 12, 31)}
STATED += [value("C-en", "C", 1, **LAST_YEAR), value("C-pl", "C", 2, **LAST_YEAR)]
STATED += [value("D-en", "D", 1, 2), value("D-pl", "D", 3)]
STATED += [value("E-en", "E", 1), value("E-en", "E", 4, period_start=date(2024, 7, 1)), value("E-pl", "E", 2)]
STATED += [value("F-en", "F", 1), value("F-en", "F", 4, 5, period_start=date(2024, 7, 1)), value("F-pl", "F", 2)]
STATED += [value("G-1", "G", 1), value("G-2", "G", 2), value("G-3", "G", 3)]


def reports(stated: list[dict[str, Any]]) -> dict[str, pa.Table]:
    """The old table and the two new ones for the same values."""

    def periods(one: dict[str, Any]) -> int:
        same = [row for row in stated if all(row[name] == one[name] for name in ("fxo_id", "concept", "unit_code"))]
        return sum(row["period_end"] == END for row in same)

    old = [
        {name: row[name] for name in FACT if name in row} | {"value": row["numbers"][0]}
        for row in stated
        if row["period_end"] == END and len(row["numbers"]) == 1 and periods(row) == 1
    ]
    items = [
        {name: row[name] for name in ITEM if name in row}
        | {"filing_key": f"xbrl_filings:{row['fxo_id']}", "value": number, "value_order": order}
        | {"values_differ": len(row["numbers"]) > 1, "values_reported": len(row["numbers"])}
        for row in stated
        for order, number in enumerate(row["numbers"], 1)
    ]
    leis = {row["fxo_id"]: row["lei"] for row in stated}
    filings = [
        {"filing_key": f"xbrl_filings:{number}", "channel": "ESEF", "lei": lei, "period_end": END}
        for number, lei in leis.items()
    ]
    filings.append({"filing_key": "knf_espi:77", "channel": "ESPI"})
    return {
        "esef_financial_fact": table(FACT, old),
        "fact_regulatory_filing": table(FILING, filings),
        "fact_regulatory_filing_item": table(ITEM, items),
    }


def companies(gold: list[str], silver: list[str], bronze: int = 3) -> dict[str, pa.Table]:
    """Polish companies in the British register; gold and silver name those that arrived."""
    raw = [{"company_number": str(n), "country_of_origin": " POLAND", "raw_sha256": "a"} for n in range(1, bronze + 1)]
    raw.append({"company_number": "9", "country_of_origin": "FRANCE", "raw_sha256": "a"})
    clean = [{"company_number": number, "raw_sha256": "b" if number == "8" else "a"} for number in silver]
    known = [{"organisation_key": f"GB-COH:{n}", "register_numbers": f"|GB-COH:{n}|", "is_current": True} for n in gold]
    known[0] |= {"organisation_key": "LEI:X", "register_numbers": f"|KNF:ae1|GB-COH:{gold[0]}|"}
    known += [known[0] | {"is_current": False}, {"organisation_key": "_U", "is_current": True}]
    known.append({"organisation_key": "KNF:ae2", "register_numbers": "|KNF:ae2|", "is_current": True})
    return {
        "companies_house_companies": table(COMPANY, raw),
        "companies_house_poland_origin": table(COMPANY, clean),
        "company_uk_poland_origin": table(COMPANY, [{"company_number": number} for number in gold]),
        "dim_organisation": table(ORGANISATION, known),
    }


def main() -> int:
    """All scenarios of QUAL-009."""
    cases = Cases()
    all_three = ["1", "2", "3"]
    samples = {
        "all there": companies(all_three, all_three),
        "one missing in Gold": companies(["1", "3"], all_three),
        "one twice in Gold": companies([*all_three, "2"], all_three),
        "one missing in Silver": companies(["1", "2"], ["1", "2"]),
        "another file and a number twice": companies(["1", "8", "8"], ["1", "8", "8"]),
    }

    def new(sql: str, lake: dict[str, pa.Table], *old: str) -> list[dict[str, Any]]:
        return run(sql, {name: held for name, held in lake.items() if name not in old})[0]

    def both() -> str:
        esef, house = file(ESEF), file(HOUSE)
        lake = reports(STATED)
        wrong = new(esef, lake, "esef_financial_fact") != run(OLD_ESEF, lake)[0]
        for held in samples.values():
            wrong += new(house, held, "company_uk_poland_origin") != run(OLD_HOUSE, held)[0]
        return f"{int(wrong)} differences"

    cases.same("S-QUAL-009-1", "2 checks", found=both, expected="0 differences")
    for words, held in samples.items():
        cases.same(
            "S-QUAL-009-1",
            f"companies: {words}",
            found=lambda held=held: new(file(HOUSE), held, "company_uk_poland_origin"),
            expected=run(OLD_HOUSE, held)[0],
        )
    cases.same(
        "S-QUAL-009-1",
        "reports: the issuers A and G, with their filings",
        found=lambda: [
            (row["lei"], row["filings"], row["values_distinct"], row["value_min"], row["value_max"], row["fxo_ids"])
            for row in new(file(ESEF), reports(STATED), "esef_financial_fact")
        ],
        expected=[("A", 2, 2, 100.0, 110.0, "A-en,A-pl"), ("G", 3, 3, 1.0, 3.0, "G-1,G-2,G-3")],
    )

    def two_values() -> str:
        found = new(file(ESEF), reports(STATED[:4]), "esef_financial_fact")
        right = [(row["lei"], row["period_end"].year) for row in found] == [("A", 2024)]
        return f"{len(found)} row" if right else str(found)

    cases.same("S-QUAL-009-2", "2 values, 2024", found=two_values, expected="1 row")
    cases.same(
        "S-QUAL-009-2",
        "it only warns, as today",
        found=lambda: (two_values(), run(file(ESEF), {k: v for k, v in reports(STATED).items() if "esef" not in k})[1]),
        expected=("1 row", {"severity": "warn"}),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
