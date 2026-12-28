"""What the checks of QUAL-009 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import duckdb
from jinja2 import Environment
import pyarrow as pa

ESEF = "warehouse/tests/esef_issuer_period_values_differ.sql"
HOUSE = "warehouse/tests/companies_house_poland_origin_complete.sql"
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
