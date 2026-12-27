"""Made-up rows of the clean tables behind gold.dim_organisation, for the proofs of DIM-014, DIM-015 and DIM-016."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

from ops.proof import store as stores

BASIS = {"source_version": "20260101T000000Z", "raw_sha256": "0" * 64}
Rows = Iterable[tuple[Any, ...]]


def _rows(names: str, rows: Rows, **more: Any) -> list[dict[str, Any]]:
    return [{**dict(zip(names.split(), row, strict=True)), **more, **BASIS} for row in rows]


def _put(store: stores.Store, table: str, rows: list[dict[str, Any]], **kinds: Any) -> None:
    """A table whose columns are text when no other kind can be seen."""
    import pyarrow as pa

    found = pa.Table.from_pylist(rows).schema
    known = {name: pa.type_for_alias(kind) for name, kind in kinds.items()}
    fields = [
        pa.field(field.name, known.get(field.name, pa.string() if pa.types.is_null(field.type) else field.type))
        for field in found
    ]
    store.put(table, rows, pa.schema(fields))


def put_companies(store: stores.Store, krs: Rows, gleif: Rows, uk: Rows) -> None:
    """silver.ms_krs_entities (number, name, nip, regon, has a current extract), silver.gleif_legal_entities (lei,
    name, category, jurisdiction, country of the head office, authority, number there) and
    silver.companies_house_poland_origin (number, name)."""
    texts = "seat_voivodeship seat_powiat seat_gmina seat_town share_capital_currency main_pkd_code"
    days = {"registered_on": date(2010, 1, 1), "last_entry_on": date(2020, 1, 1), "requested_on": date(2026, 1, 1)}
    flags = {"in_liquidation": False, "in_bankruptcy": False, "has_opp_status": False, "share_capital": 5000.0}
    more = {"register": "P", "legal_form": "SPÓŁKA", "seat_country": "POLSKA", **dict.fromkeys(texts.split())}
    _put(
        store,
        "silver.ms_krs_entities",
        _rows("krs_number name nip regon has_current_extract", krs, **more, **days, **flags),
    )
    names = """lei legal_name entity_category legal_jurisdiction hq_address_country registration_authority_id
        registration_authority_entity_id"""
    _put(store, "silver.gleif_legal_entities", _rows(names, gleif, entity_status="ACTIVE"))
    texts = "company_category sic_text_1 sic_text_2 sic_text_3 sic_text_4 post_town address_country"
    days = {"snapshot_date": date(2026, 1, 1), "incorporation_date": date(2010, 1, 1)}
    more = {"country_of_origin": "POLAND", "company_status": "Active", **dict.fromkeys(texts.split()), **days}
    _put(store, "silver.companies_house_poland_origin", _rows("company_number company_name", uk, **more))


def put_institutions(store: stores.Store, rspo: Rows, radon: Rows, knf: Rows, esef: Rows, openalex: Rows) -> None:
    """silver.rspo_institutions (number, year, is a school, type), silver.radon_institutions (uuid, name, regon, nip,
    krs), silver.knf_entities_esma_entries (entry, name, lei, lei of the head office), silver.xbrl_filings_filings
    (lei, name, end of the period) and silver.openalex_institutions_pl (id, name)."""
    texts = """school_year gmina_teryt powiat_teryt voivodeship_teryt gmina_type institution_type_id unit_kind_id
        unit_kind_name main_entity_id parent_entity_id parent_type_id parent_type_name public_status_id
        public_status_name pupil_category_id pupil_category_name school_specificity_id school_specificity_name
        organisational_link_id organisational_link_name governing_body_type_id governing_body_type_name
        governing_body_class registering_body_type_id registering_body_type_name registering_voivodeship_teryt
        registering_powiat_teryt registering_gmina_teryt pupils classes teachers"""
    names = "rspo_number reference_year is_school institution_type_name"
    _put(store, "silver.rspo_institutions", _rows(names, rspo, **dict.fromkeys(texts.split())))
    texts = """institution_uid polon_id kind_code kind_name university_type_code university_type_name
        science_institution_type_code science_institution_type_name status_code voivodeship city country
        supervising_institution_uuid supervising_institution_name"""
    days = ("start_date", "liquidation_start_date", "liquidation_date")
    _put(
        store,
        "silver.radon_institutions",
        _rows("institution_uuid name regon nip krs", radon, status_name="Działająca", **dict.fromkeys(texts.split()),
              **dict.fromkeys(days)),
        **dict.fromkeys(days, "date32"),
    )  # fmt: skip
    texts = """commercial_name entity_type_code entity_type_label office_type legal_form competent_authority
        host_member_states"""
    days = ("authorised_on", "withdrawn_on", "last_updated_on")
    _put(
        store,
        "silver.knf_entities_esma_entries",
        _rows("entry_id entity_name lei head_office_lei", knf, status="Active", esma_db_id=1, funds_count=0,
              **dict.fromkeys(texts.split()), **dict.fromkeys(days)),
        **dict.fromkeys(days, "date32"),
    )  # fmt: skip
    more = {"country_code": "PL", "date_added": datetime(2026, 1, 1)}
    _put(store, "silver.xbrl_filings_filings", _rows("lei issuer_name period_end", esef, **more))
    texts = "institution_uri ror institution_type geo_city geo_region parent_ids_json"
    more = {"latitude": 52.0, "longitude": 19.0, "works_count": 1, "cited_by_count": 1, "country_code": "PL"}
    _put(
        store,
        "silver.openalex_institutions_pl",
        _rows("institution_id display_name", openalex, **more, updated_at=datetime(2026, 1, 1),
              **dict.fromkeys(texts.split())),
    )  # fmt: skip


# One row for each table of put_institutions, for a proof that has nothing to say about them, and the keys they get.
NO_ROWS: dict[str, list[tuple[Any, ...]]] = {
    "rspo": [(900001, 2025, True, "Szkoła podstawowa")],
    "radon": [("uuid-0", "Uczelnia Zerowa", None, None, None)],
    "knf": [("ae0", "Dom Zerowy", None, None)],
    "esef": [("ZEROZEROZEROZERO0000", "Zero", date(2024, 12, 31))],
    "openalex": [("I0", "Zero Institute")],
}
NO_KEYS = {"RSPO:900001", "POLON:uuid-0", "KNF:ae0", "LEI:ZEROZEROZEROZERO0000", "OPENALEX:I0"}
