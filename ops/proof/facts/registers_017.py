"""Scenario check of FACTS-017: registers (medicines, pharmacies, contracts) get their final names.

Written by the architect before the change; ops/proof/renamed.py says how it is proven. The files keep their names. In
each .sql file only the line with `config` changes: `alias` becomes the new name, and `meta` says what the table is:

    meta={"table_type": "source_dimension"}

Everything else of the line, the columns and the rows stay. A comment in these files that names a table by its old name
gets the new one.
"""

from __future__ import annotations

from ops.proof.renamed import Renamed, prove

PROVES = [
    "warehouse/models/gold/cez_medicinal_product.sql",
    "warehouse/models/gold/cez_pharmacy.sql",
    "warehouse/models/gold/cez_wholesaler.sql",
    "warehouse/models/gold/nfz_contracts_agreement.sql",
]
SOURCE_LIST = {"table_type": "source_dimension"}
RENAMED = [
    Renamed(
        "cez_medicinal_product",
        "dim_cez_registers_medicinal_product",
        (
            "product_id, state_date, product_name, common_name, product_type, pharmaceutical_form, strength, "
            "authorisation_holder, procedure_type, authorisation_number, authorisation_validity, "
            "authorisation_valid_until, legal_basis, animal_use_ban, atc_codes, source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "cez_pharmacy",
        "dim_cez_registers_pharmacy",
        (
            "pharmacy_id, state_date, status, is_active, pharmacy_type, opening_date, permit_kind, "
            "permit_issue_date, permit_withdrawal_date, permit_expiry_date, issuing_authority, voivodeship_name, "
            "voivodeship_code, voivodeship_key, powiat_name, powiat_source_code, powiat_key, gmina_name, locality, "
            "terc, simc, mail_order, source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "cez_wholesaler",
        "dim_cez_registers_wholesaler",
        (
            "wholesaler_id, state_date, status, is_active, wholesaler_type, permit_issue_date, "
            "permit_withdrawal_date, permit_expiry_date, voivodeship_name, voivodeship_code, voivodeship_key, "
            "powiat_name, powiat_source_code, powiat_key, gmina_name, locality, terc, simc, source_version, "
            "raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "nfz_contracts_agreement",
        "dim_nfz_contracts_agreement",
        (
            "agreement_id, contract_year, branch_code, voivodeship_key, agreement_code, technical_code, origin_code, "
            "service_type_code, service_type_name, amount_pln, updated_at, provider_code, source_version, "
            "raw_sha256"
        ),
        SOURCE_LIST,
    ),
]
# the clean tables the models read: the columns they use, and the values that matter to them
READS = {
    "cez_medicinal_products": (
        (
            "state_date date, product_id, product_name, common_name, product_type, pharmaceutical_form, strength, "
            "authorisation_holder, procedure_type, authorisation_number, authorisation_validity, "
            "authorisation_valid_until date, legal_basis, animal_use_ban flag, atc_codes texts"
        ),
        {},
    ),
    "cez_pharmacies": (
        (
            "state_date date, pharmacy_id, status, is_active flag, pharmacy_type, opening_date date, permit_kind, "
            "permit_issue_date date, permit_withdrawal_date date, permit_expiry_date date, issuing_authority, "
            "voivodeship_name, voivodeship_code, powiat_name, powiat_key, gmina_name, locality, terc, simc, "
            "mail_order flag"
        ),
        {"powiat_key": "_X"},
    ),
    "cez_wholesalers": (
        (
            "state_date date, wholesaler_id, status, is_active flag, wholesaler_type, permit_issue_date date, "
            "permit_withdrawal_date date, permit_expiry_date date, voivodeship_name, voivodeship_code, powiat_name, "
            "gmina_name, locality, terc, simc"
        ),
        {},
    ),
    "nfz_contracts_agreements": (
        (
            "agreement_id, contract_year int, branch_code, agreement_code, technical_code, origin_code, "
            "service_type_code, service_type_name, amount_pln number, updated_at time, provider_code"
        ),
        {},
    ),
}
RESULTS = [
    "dim_cez_registers_medicinal_product, same rows",
    "dim_cez_registers_pharmacy, same rows",
    "dim_cez_registers_wholesaler, same rows",
    "dim_nfz_contracts_agreement, same rows",
    "0 readers",
    "listed, 0 deleted",
]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-017", RENAMED, READS, RESULTS))
