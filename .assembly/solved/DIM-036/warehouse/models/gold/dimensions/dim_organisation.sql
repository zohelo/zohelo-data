{{ config(alias='dim_organisation') }}
{# Gold dimension (DIM-014, DIM-036): one row per organisation, known by the numbers of the registers, never by name.
   Built from the clean tables only: the companies of the KRS with a current extract, the companies of Companies House
   (companies of Poland) and the GLEIF records of Poland (legal jurisdiction or head office in PL) that name a KRS number
   (RA000484), or that name a company number of Companies House (RA000585), or that are of any other authority.
   A record of a sole proprietor is never taken. A GLEIF record joins the company it names when it is the only record
   with that number and that number is in the KRS or in Companies House; otherwise (several records, or a number in no
   other register) it is an organisation of its own. The unknown organisation has key '_U'. #}
with krs as (
    select
        krs_number,
        name,
        nip,
        case when length(regon) = 14 and regon like '%00000' then substr(regon, 1, 9) else regon end as regon
    from {{ ref('ms_krs_entities') }}
    where has_current_extract
),

companies as (
    select
        company_number,
        company_name
    from {{ source('companies_house_silver', 'companies_house_poland_origin') }}
),

gleif as (
    select
        g.lei,
        g.legal_name,
        g.legal_jurisdiction,
        g.registration_authority_id as authority,
        g.registration_authority_entity_id as number
    from {{ source('silver_entities', 'gleif_legal_entities') }} as g
    where
        g.entity_category is distinct from 'SOLE_PROPRIETOR'
        and (
            g.legal_jurisdiction = 'PL'
            or g.hq_address_country = 'PL'
            or g.registration_authority_id = 'RA000484'
            or (
                g.registration_authority_id = 'RA000585'
                and g.registration_authority_entity_id in (select c.company_number from companies as c)
            )
        )
),

counted as (
    select
        g.*,
        count(*) over (partition by g.authority, g.number) as records
    from gleif as g
),

seeds as (
    select
        k.krs_number as krs,
        k.regon,
        k.nip,
        null as company_number,
        k.name,
        'PL' as country,
        l.lei,
        l.legal_name as gleif_name
    from krs as k
    left join counted as l on l.authority = 'RA000484' and k.krs_number = l.number and l.records = 1
    union all
    select
        null as krs,
        null as regon,
        null as nip,
        c.company_number,
        c.company_name as name,
        'GB' as country,
        l.lei,
        l.legal_name as gleif_name
    from companies as c
    left join counted as l on l.authority = 'RA000585' and c.company_number = l.number and l.records = 1
    union all
    select
        case when g.authority = 'RA000484' and g.records = 1 then g.number end as krs,
        null as regon,
        null as nip,
        null as company_number,
        g.legal_name as name,
        left(g.legal_jurisdiction, 2) as country,
        g.lei,
        null as gleif_name
    from counted as g
    where not (
        g.records = 1
        and (
            (g.authority = 'RA000484' and g.number in (select k.krs_number from krs as k))
            or (g.authority = 'RA000585' and g.number in (select c.company_number from companies as c))
        )
    )
),

organisations as (
    select
        krs,
        regon,
        nip,
        company_number,
        lei,
        name,
        country,
        case
            when
                gleif_name is not null
                and lower(regexp_replace(trim(gleif_name), '\s+', ' ', 'g'))
                <> lower(regexp_replace(trim(name), '\s+', ' ', 'g'))
                then 'gleif: ' || gleif_name
        end as other_names
    from seeds
),

keyed as (
    select
        *,
        coalesce(
            'KRS:' || krs, 'REGON:' || regon, 'NIP:' || nip, 'LEI:' || lei, 'GB-COH:' || company_number
        ) as organisation_key,
        case when company_number is not null then '|GB-COH:' || company_number || '|' end as register_numbers
    from organisations
)

select
    {{ poc_sk('organisation', ['organisation_key']) }} as organisation_sk,
    organisation_key,
    name,
    krs,
    regon,
    nip,
    lei,
    register_numbers,
    country,
    other_names,
    other_names is not null as registers_differ,
    true as is_current,
    false as is_special,
    false as is_inferred
from keyed

union all

select
    {{ poc_sk('organisation', ["'_U'"]) }} as organisation_sk,
    '_U' as organisation_key,
    'Unknown' as name,
    null as krs,
    null as regon,
    null as nip,
    null as lei,
    null as register_numbers,
    null as country,
    null as other_names,
    false as registers_differ,
    true as is_current,
    true as is_special,
    false as is_inferred
