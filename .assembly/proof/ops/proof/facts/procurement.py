"""Scenario check of FACTS-015: the notices of the Polish bulletin (BZP) and of TED are one table.

Written by the architect before the code. It fills the tables the model reads in the temporary store, builds
gold.fact_procurement_notice with dbt and reads it. The model reads

    silver.uzp_bzp_notices, silver.ted_notices
    gold_stage.map_geography        ref('poc_map_geography'), the area of a code, by source_system and source_code
    gold.dim_organisation           (names in .assembly/agreed/), its rows with is_current

Columns, one row per notice
    notice_key          'uzp_bzp:<notice_number>' or 'ted_notices:<publication_number>'
    notice_number       notice_number or publication_number
    source_system       'uzp_bzp' or 'ted_notices'; also source_sk, source_version, raw_sha256
    date_key            publication_date
    notice_type         as published
    title               BZP: order_object; TED: empty (not in the clean table)
    geography_key, geography_sk   the area of the buyer, by the rules of the models gold/uzp_bzp_notice.sql and
                        gold/ted_notice.sql. TED can name several buyers: one area is taken, several become 'PL', none
                        is '_Z'; codes of other countries and PLZ do not count. BZP: '_Z' without a province. A code
                        that maps to nothing is '_X'
    cpv_codes           list as in the clean table
    value, currency     BZP: contract_value and its currency, else estimated_value and its currency; TED: the estimated
                        value and its currency. Never converted, empty when not published
    value_kind          'contract' or 'estimated', empty without a value
    buyer_name          BZP: organization_name, always; TED: empty, because the names of its buyers are not loaded
    organisation_sk     BZP: the current organisation whose nip (10 digits) or regon (9 or 14 digits) equals the digits
                        of organization_national_id, when exactly one fits. Else, and for TED, the unknown one,
                        poc_sk('organisation', ["'_U'"]). A name is never compared
    other_notice_keys   list of the notice_key of the same tender in the other source, sorted, an empty list without
                        one. The two belong together only when the printed text of the BZP notice (order_object) names
                        the publication number of the TED notice (1 to 8 digits, '-', 4 digits, not part of a longer
                        number) and TED has it. Both rows get the mark and both stay

A total over several currencies has no meaning. The properties file says so with `meta: {total_within: [currency]}`: a
reader that adds up `value` refuses when the rows hold more than one of what is named there. The check adds up by that
rule. `meta` also has table_type fact, fact_type transaction and grain [notice_key]; the file tests that it is unique.

Limits of rows (`rows_at_most` in the same file, read by warehouse/declared.py): 700,000.
"""

from __future__ import annotations

from hashlib import md5
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.store import ROOT, Store
from ops.proof.tables import fill

PROVES = [
    "warehouse/models/gold/events/fact_procurement_notice.sql",
    "warehouse/models/gold/events/_fact_procurement_notice.yml",
]
TABLE = "gold.fact_procurement_notice"
BZP = """notice_number, bzp_number, object_id, notice_type, publication_ts_utc time, publication_date date, tender_id,
    client_type, order_type, tender_type, is_below_eu_threshold flag, order_object, cpv_codes texts,
    submitting_offers_ts_utc time, procedure_result, organization_id, organization_national_id, organization_name,
    organization_city, organization_province, organization_country, contractors long, contractor_provinces texts,
    parts_concluded long, parts_cancelled long, contract_value_lines long, contract_value_unparsed long,
    contract_value number, contract_value_currency, estimated_value_lines long, estimated_value number,
    estimated_value_currency, stats_count int, entity, ingested_at, source_row_number long"""
TED = """publication_number, publication_year int, notice_url, notice_type, form_type, publication_date date,
    dispatch_date date, procedure_type, contract_nature texts, cpv_codes texts, buyer_countries texts,
    buyer_nuts texts, buyer_legal_types texts, estimated_value number, estimated_value_currency, day_total_notices int,
    entity, ingested_at, source_row_number long"""
AREAS = "source_system, source_code, geography_key, matched flag"
BUYERS = "organisation_sk long, organisation_key, name, krs, regon, nip, lei, is_current flag"


def key(*parts: str) -> int:
    """The surrogate key as the macro poc_sk makes it (warehouse/macros/poc_keys.sql)."""
    number = int(md5("|".join(parts).encode(), usedforsecurity=False).hexdigest()[:16], 16)
    return number - 2**64 if number >= 2**63 else number


def bzp(number: str, **more: Any) -> dict[str, Any]:
    """One notice of the Polish bulletin."""
    row = {"notice_number": number, "notice_type": "ContractNotice", "publication_date": "2026-01-20"}
    return {**row, "cpv_codes": ["45000000-7"], "organization_province": "PL14", **more}


def ted(number: str, nuts: list[str], **more: Any) -> dict[str, Any]:
    """One notice of TED."""
    row = {"publication_number": number, "notice_type": "cn-standard", "publication_date": "2026-01-22"}
    return {**row, "cpv_codes": ["33100000"], "buyer_nuts": nuts, "buyer_countries": ["POL"], **more}


def buyer(name: str, number: int, *, current: bool = True, **numbers: str) -> dict[str, Any]:
    """One version of an organisation."""
    return {"organisation_sk": number, "organisation_key": name, "name": name, "is_current": current, **numbers}


HOSPITAL = "Szpital Miejski"
BZP_ROWS = [
    bzp("2026/BZP 1/01", order_object="Budowa mostu", organization_national_id="526-10-37-820",
        organization_name="Gmina Testowa", contract_value=1000.0, contract_value_currency="PLN",
        estimated_value=1200.0, estimated_value_currency="PLN"),
    bzp("2026/BZP 2/01", order_object="Dostawa leków, ogłoszenie nr 5001-2026 (5001-2026)", organization_name=HOSPITAL,
        organization_national_id="9999999999", organization_province=None, estimated_value=500.0,
        estimated_value_currency="EUR"),
    bzp("2026/BZP 3/01", order_object="Umowa 15001-2026 i 5001-20261", organization_national_id="012345678",
        organization_name="Powiat", organization_province="PL99"),
    bzp("2026/BZP 4/01", order_object="Dostawa leków, 7777-2026", organization_national_id="012345678",
        organization_name=HOSPITAL),
    bzp("2026/BZP 5/01", organization_national_id="5555555555", organization_name="Two of them"),
    bzp("2026/BZP 6/01", organization_national_id=None, organization_name=HOSPITAL),
    bzp("2026/BZP 7/01", organization_national_id="12345678901234", organization_name="Oddział"),
]  # fmt: skip
TED_ROWS = [
    ted("5001-2026", ["PL911"], estimated_value=700.0, estimated_value_currency="EUR"),
    ted("5002-2026", ["PL911", "PL21"]),
    ted("5003-2026", []),
    ted("5004-2026", ["PL21", "PL213"]),
    ted("5005-2026", ["PL21", "PLZZZ", "DE300"]),
]
AREA_ROWS = [
    {"source_system": "uzp_bzp", "source_code": "PL14", "geography_key": "TERC:14", "matched": True},
    {"source_system": "ted_notices", "source_code": "PL9", "geography_key": "TERC:14", "matched": True},
    {"source_system": "ted_notices", "source_code": "PL21", "geography_key": "TERC:12", "matched": True},
    {"source_system": "other", "source_code": "PL14", "geography_key": "TERC:02", "matched": True},
]
UNKNOWN = key("organisation", "_U")
BUYER_ROWS = [
    buyer("_U", UNKNOWN),
    buyer("Gmina Testowa", 1, nip="5261037820"),
    buyer("Gmina Testowa, old", 2, current=False, nip="5261037820"),
    buyer("Powiat", 3, regon="012345678"),
    buyer("Pair A", 4, nip="5555555555"),
    buyer("Pair B", 5, nip="5555555555"),
    buyer(HOSPITAL, 6, nip="1111111111"),
    buyer("Oddział", 7, regon="12345678901234"),
]


class Notices:
    """The table, built once from the rows above."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.found: dict[str, dict[str, Any]] = {}

    def build(self) -> str:
        """Fills the tables the model reads, builds it and counts its rows."""
        fill(self.store, "silver.uzp_bzp_notices", BZP, BZP_ROWS)
        fill(self.store, "silver.ted_notices", TED, TED_ROWS)
        fill(self.store, "gold_stage.map_geography", AREAS, AREA_ROWS)
        fill(self.store, "gold.dim_organisation", BUYERS, BUYER_ROWS)
        self.store.build("fact_procurement_notice")
        rows = self.store.rows(TABLE)
        self.found = {row["notice_key"]: row for row in rows}
        return f"{len(rows)} rows"

    def says(self, notice: str, *columns: str) -> str:
        """These columns of one notice; an empty one reads "empty"."""
        row = self.found[notice]
        return ", ".join("empty" if row[column] is None else str(row[column]) for column in columns)

    def together(self, *notices: str) -> str:
        """How many rows the notices of one tender have, and whether each names all others."""
        rows = [self.found[name] for name in notices if name in self.found]
        marked = all(row["other_notice_keys"] == [n for n in notices if n != row["notice_key"]] for row in rows)
        return f"{len(rows)} rows, {'marked' if marked else 'not marked'}"

    def buyer(self, notice: str) -> str:
        """The organisation the row points to, and the printed name."""
        names = {row["organisation_sk"]: row["organisation_key"] for row in BUYER_ROWS}
        row = self.found[notice]
        name = "unknown" if row["organisation_sk"] == UNKNOWN else names.get(row["organisation_sk"], "not in the table")
        return f"{name}, printed {row['buyer_name']}"

    def total(self, *currencies: str) -> str:
        """The sum of the values in these currencies, by the rule that the properties file gives."""
        rows = [row for row in self.found.values() if row["value"] is not None and row["currency"] in currencies]
        properties = yaml.safe_load((ROOT / PROVES[1]).read_text(encoding="utf-8"))
        model = next(m for m in properties["models"] if m["name"] == "fact_procurement_notice")
        rule = model.get("config", {}).get("meta", model.get("meta", {}))["total_within"]
        kinds = {tuple(row[column] for column in rule) for row in rows}
        if len(kinds) > 1:
            return f"refused: {len(kinds)} currencies" if rule == ["currency"] else f"refused by {rule}"
        return f"{sum(row['value'] for row in rows):.0f}"


def main() -> int:
    """All scenarios of FACTS-015."""
    cases = Cases()
    one, two, three, four = (f"S-FACTS-015-{number}" for number in (1, 2, 3, 4))
    with Store() as store:
        notices = Notices(store)
        cases.same(one, "all notices of both sources", found=notices.build, expected="12 rows")
    first, second, tender = "uzp_bzp:2026/BZP 1/01", "uzp_bzp:2026/BZP 2/01", "ted_notices:5001-2026"
    cases.same(
        one,
        "a notice of each source",
        found=lambda: f"{len([notices.found[name] for name in (first, tender)])} rows",
        expected="2 rows",
    )
    said = ("source_system", "notice_number", "date_key", "notice_type", "geography_key", "cpv_codes")
    value = ("value", "currency", "value_kind")
    cases.same(
        one,
        "the notice of the Polish bulletin",
        found=lambda: [notices.says(first, *said), notices.says(first, "title", *value), notices.buyer(first)],
        expected=[
            "uzp_bzp, 2026/BZP 1/01, 2026-01-20, ContractNotice, TERC:14, ['45000000-7']",
            "Budowa mostu, 1000.0, PLN, contract",
            "Gmina Testowa, printed Gmina Testowa",
        ],
    )
    cases.same(
        one,
        "the notice of TED",
        found=lambda: [notices.says(tender, *said), notices.says(tender, "title", *value), notices.buyer(tender)],
        expected=[
            "ted_notices, 5001-2026, 2026-01-22, cn-standard, TERC:14, ['33100000']",
            "empty, 700.0, EUR, estimated",
            "unknown, printed None",
        ],
    )
    cases.same(
        one,
        "an estimated value and no value",
        found=lambda: [notices.says(second, *value), notices.says("uzp_bzp:2026/BZP 3/01", *value)],
        expected=["500.0, EUR, estimated", "empty, empty, empty"],
    )
    cases.same(
        one,
        "areas: not given, not known, several, none, two codes of one area",
        found=lambda: [
            notices.says(name, "geography_key")
            for name in (second, "uzp_bzp:2026/BZP 3/01", *(f"ted_notices:500{number}-2026" for number in (2, 3, 4, 5)))
        ],
        expected=["_Z", "_X", "PL", "_Z", "TERC:12", "TERC:12"],
    )
    cases.same(
        one,
        "the key of the area",
        found=lambda: notices.found[first]["geography_sk"] == key("geography", "TERC:14"),
        expected=True,
    )
    cases.same(
        two, "one tender in both places", found=lambda: notices.together(tender, second), expected="2 rows, marked"
    )
    cases.same(
        two,
        "a longer number, a number TED does not have, and a TED notice nobody names",
        found=lambda: [
            notices.found[name]["other_notice_keys"]
            for name in ("uzp_bzp:2026/BZP 3/01", "uzp_bzp:2026/BZP 4/01", "ted_notices:5002-2026", first)
        ],
        expected=[[], [], [], []],
    )
    cases.same(
        three, "a total over EUR and PLN", found=lambda: notices.total("EUR", "PLN"), expected="refused: 2 currencies"
    )
    cases.same(three, "a total in one currency", found=lambda: notices.total("EUR"), expected="1200")
    cases.same(
        four,
        "a buyer who is not in the list",
        found=lambda: notices.buyer(second),
        expected=f"unknown, printed {HOSPITAL}",
    )
    cases.same(
        four,
        "the example",
        found=lambda: "unknown, name kept" if notices.buyer(second) == f"unknown, printed {HOSPITAL}" else "not so",
        expected="unknown, name kept",
    )
    cases.same(
        four,
        "found by REGON of 9 and 14 digits, not by a name, not when two fit",
        found=lambda: [notices.buyer(f"uzp_bzp:2026/BZP {number}/01") for number in (3, 5, 6, 7)],
        expected=[
            "Powiat, printed Powiat",
            "unknown, printed Two of them",
            f"unknown, printed {HOSPITAL}",
            "Oddział, printed Oddział",
        ],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
