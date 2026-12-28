{{ config(alias='dim_nfz_contracts_agreement', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; docs/gold-coverage.md rule 8): one row per agreement of the
   NFZ contracts API (register PLS-014) in the landed contract years (2019 to the API's end year), keyed by the API's
   agreement_id (one id per agreement and contract year; a multi-year agreement has one id per year), from
   silver.nfz_contracts_agreements (newest copy of each year and branch). Every Silver attribute as published: contract
   year, NFZ regional branch, agreement code, technical and origin codes, service type code and name, the agreement's
   amount for the year in PLN (a contract ceiling, not expenditure; null where NFZ publishes none, all of service type
   12, and 0.00 where NFZ publishes 0.00, never changed: the terms forbid modifying the data), the API's updated-at and
   the NFZ provider code. No provider name, NIP, REGON, registry number or place: Bronze never loads them (providers
   include natural persons; owner GDPR review before any person-level load).
   voivodeship_key: the TERC key of the branch's voivodeship (branch codes 01-16 in the voivodeships' alphabetical
   order) through poc_map_geography source nfz_contracts (a static list, it never reads this source's tables); '_X'
   when the map does not hold the code. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'nfz_contracts'
)

select
    a.agreement_id,
    a.contract_year,
    a.branch_code,
    coalesce(g.geography_key, '_X') as voivodeship_key,
    a.agreement_code,
    a.technical_code,
    a.origin_code,
    a.service_type_code,
    a.service_type_name,
    a.amount_pln,
    a.updated_at,
    a.provider_code,
    a.source_version,
    a.raw_sha256
from {{ ref('nfz_contracts_agreements') }} as a
left join geo as g on a.branch_code = g.source_code
