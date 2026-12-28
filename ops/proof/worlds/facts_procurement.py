"""What the checks of FACTS-015 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from hashlib import md5
from typing import Any

import yaml

from ops.proof.filled import fill
from ops.proof.store import ROOT, Store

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
        rows = self.store.rows(TABLE) if self.store.exists(TABLE) else []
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
        properties = yaml.safe_load(
            (ROOT / "warehouse/models/gold/events/_fact_procurement_notice.yml").read_text(encoding="utf-8")
        )
        model = next(m for m in properties["models"] if m["name"] == "fact_procurement_notice")
        rule = model.get("config", {}).get("meta", model.get("meta", {}))["total_within"]
        kinds = {tuple(row[column] for column in rule) for row in rows}
        if len(kinds) > 1:
            return f"refused: {len(kinds)} currencies" if rule == ["currency"] else f"refused by {rule}"
        return f"{sum(row['value'] for row in rows):.0f}"
