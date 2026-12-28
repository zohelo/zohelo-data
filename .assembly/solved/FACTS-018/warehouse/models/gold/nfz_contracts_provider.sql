{{ config(alias='dim_nfz_contracts_provider', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; docs/gold-coverage.md rule 8): one row per healthcare
   provider of the NFZ contracts API (register PLS-014) that holds an agreement in the landed contract years, keyed by
   branch_code x provider_code (NFZ gives each provider a code per regional branch, so one legal entity contracting
   with two branches has two rows), from silver.nfz_contracts_providers. Every Silver attribute: first and last
   contract year, number of contract years and of agreements. The provider is known by its NFZ code only: no name,
   NIP, REGON, registry number or place (providers include natural persons; owner GDPR review before any person-level
   load).
   voivodeship_key: the TERC key of the branch's voivodeship through poc_map_geography source nfz_contracts (static
   list); '_X' when the map does not hold the code. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'nfz_contracts'
)

select
    p.branch_code,
    p.provider_code,
    coalesce(g.geography_key, '_X') as voivodeship_key,
    p.first_contract_year,
    p.last_contract_year,
    p.contract_years,
    p.agreements
from {{ ref('nfz_contracts_providers') }} as p
left join geo as g on p.branch_code = g.source_code
