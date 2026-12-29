{{ config(alias='dim_organisation') }}
{# Gold dimension (DIM-014, DIM-036, DIM-015): one row per organisation, known by the numbers of the registers,
   never by name.
   Built from the clean tables only: the companies of the KRS with a current extract, the companies of Companies House
   (companies of Poland) and the GLEIF records of Poland (legal jurisdiction or head office in PL) that name a KRS number
   (RA000484), or that name a company number of Companies House (RA000585), or that are of any other authority.
   A record of a sole proprietor is never taken. A GLEIF record joins the company it names when it is the only record
   with that number and that number is in the KRS or in Companies House; otherwise (several records, or a number in no
   other register) it is an organisation of its own. The unknown organisation has key '_U'.
   DIM-015: the records of RSPO, RAD-on, KNF, ESEF and OpenAlex join the organisation of their number (RAD-on by KRS,
   then REGON, then NIP; KNF and ESEF by LEI) or make an organisation of their own. roles lists the sources that hold
   an organisation, in the order of warehouse/dimension_rules/roles.csv. #}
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
        ) as organisation_key
    from organisations
),

gleif_known as (
    select distinct lei
    from {{ source('silver_entities', 'gleif_legal_entities') }}
    where lei is not null
),

radon_matches as (
    select
        record_id,
        priority,
        organisation_key,
        count(*) over (partition by record_id, priority) as holders
    from (
        select
            cast(r.institution_uuid as varchar) as record_id,
            1 as priority,
            k.organisation_key
        from {{ ref('radon_institutions') }} as r
        inner join keyed as k on r.krs = k.krs
        union all
        select
            cast(r.institution_uuid as varchar) as record_id,
            2 as priority,
            k.organisation_key
        from {{ ref('radon_institutions') }} as r
        inner join keyed as k on r.regon = k.regon
        union all
        select
            cast(r.institution_uuid as varchar) as record_id,
            3 as priority,
            k.organisation_key
        from {{ ref('radon_institutions') }} as r
        inner join keyed as k on r.nip = k.nip
    ) as m
),

radon_owner as (
    select
        record_id,
        arg_min(organisation_key, priority) as organisation_key
    from radon_matches
    where holders = 1
    group by record_id
),

rspo_newest as (
    select
        rspo_number,
        arg_max(institution_type_name, reference_year) as institution_type_name
    from {{ ref('rspo_institutions') }}
    group by rspo_number
),

radon_claims as (
    select
        coalesce(o.organisation_key, 'POLON:' || cast(r.institution_uuid as varchar)) as organisation_key,
        2 as source_rank,
        'radon' as label,
        r.name,
        true as is_newest,
        'POLON:' || cast(r.institution_uuid as varchar) as register_number,
        'higher_education' as role_key,
        2 as role_rank,
        null as lei,
        r.krs,
        r.regon,
        r.nip
    from {{ ref('radon_institutions') }} as r
    left join radon_owner as o on o.record_id = cast(r.institution_uuid as varchar)
),

knf_claims as (
    select
        coalesce(
            o.organisation_key,
            case when e.lei is not null then 'LEI:' || e.lei else 'KNF:' || e.entry_id end
        ) as organisation_key,
        3 as source_rank,
        'knf' as label,
        e.entity_name as name,
        true as is_newest,
        'KNF:' || e.entry_id as register_number,
        'supervised_by_knf' as role_key,
        3 as role_rank,
        e.lei,
        null as krs,
        null as regon,
        null as nip
    from {{ ref('knf_entities_esma_entries') }} as e
    left join keyed as o on e.lei = o.lei
),

esef_claims as (
    select
        coalesce(o.organisation_key, 'LEI:' || x.lei) as organisation_key,
        4 as source_rank,
        'esef' as label,
        x.issuer_name as name,
        x.period_end = max(x.period_end) over (partition by x.lei) as is_newest,
        null as register_number,
        'report_issuer' as role_key,
        4 as role_rank,
        x.lei,
        null as krs,
        null as regon,
        null as nip
    from {{ ref('xbrl_filings_filings') }} as x
    left join keyed as o on x.lei = o.lei
    where x.lei is not null
),

rspo_claims as (
    select
        'RSPO:' || cast(r.rspo_number as varchar) as organisation_key,
        5 as source_rank,
        'rspo' as label,
        r.institution_type_name || ' RSPO ' || cast(r.rspo_number as varchar) as name,
        true as is_newest,
        'RSPO:' || cast(r.rspo_number as varchar) as register_number,
        'education_institution' as role_key,
        1 as role_rank,
        null as lei,
        null as krs,
        null as regon,
        null as nip
    from rspo_newest as r
),

openalex_claims as (
    select
        'OPENALEX:' || cast(a.institution_id as varchar) as organisation_key,
        6 as source_rank,
        'openalex' as label,
        a.display_name as name,
        true as is_newest,
        'OPENALEX:' || cast(a.institution_id as varchar) as register_number,
        'research_organisation' as role_key,
        5 as role_rank,
        null as lei,
        null as krs,
        null as regon,
        null as nip
    from {{ ref('openalex_institutions_pl') }} as a
),

claims as (
    select * from radon_claims
    union all
    select * from knf_claims
    union all
    select * from esef_claims
    union all
    select * from rspo_claims
    union all
    select * from openalex_claims
),

new_orgs as (
    select
        c.organisation_key as group_key,
        coalesce(
            'KRS:' || max(c.krs), 'REGON:' || max(c.regon), 'NIP:' || max(c.nip), 'LEI:' || max(c.lei),
            min(c.register_number)
        ) as organisation_key,
        max(c.krs) as krs,
        max(c.regon) as regon,
        max(c.nip) as nip,
        max(c.lei) as lei,
        arg_min(c.name, c.source_rank) filter (where c.is_newest) as name
    from claims as c
    where c.organisation_key not in (select k.organisation_key from keyed as k)
    group by c.organisation_key
),

new_flags as (
    select
        n.organisation_key,
        n.krs,
        n.regon,
        n.nip,
        n.lei,
        n.name,
        n.lei is not null and n.krs is null and n.regon is null and n.nip is null and g.lei is null as is_inferred
    from new_orgs as n
    left join gleif_known as g on n.lei = g.lei
),

added_numbers as (
    select
        organisation_key,
        max(krs) as krs,
        max(regon) as regon,
        max(nip) as nip
    from radon_claims
    group by organisation_key
),

orgs as (
    select
        k.organisation_key,
        k.name,
        coalesce(k.krs, a.krs) as krs,
        coalesce(k.regon, a.regon) as regon,
        coalesce(k.nip, a.nip) as nip,
        k.lei,
        k.country,
        false as is_inferred
    from keyed as k
    left join added_numbers as a on k.organisation_key = a.organisation_key
    union all
    select
        organisation_key,
        name,
        krs,
        regon,
        nip,
        lei,
        case when is_inferred then null else 'PL' end as country,
        is_inferred
    from new_flags
),

owned as (
    select
        coalesce(n.organisation_key, c.organisation_key) as organisation_key,
        c.source_rank,
        c.label,
        c.name,
        c.is_newest,
        c.register_number,
        c.role_key,
        c.role_rank
    from claims as c
    left join new_orgs as n on c.organisation_key = n.group_key
),

roles as (
    select
        organisation_key,
        '|' || string_agg(role_key, '|' order by role_rank) || '|' as roles
    from (select distinct
        organisation_key,
        role_key,
        role_rank
    from owned) as d
    group by organisation_key
),

registers as (
    select
        organisation_key,
        '|' || string_agg(register, '|' order by register) || '|' as register_numbers
    from (
        select
            organisation_key,
            register_number as register
        from owned
        where register_number is not null
        union
        select
            organisation_key,
            'GB-COH:' || company_number as register
        from keyed
        where company_number is not null
    ) as n
    group by organisation_key
),

other_parts as (
    select
        organisation_key,
        1 as source_rank,
        other_names as other_text
    from keyed
    where other_names is not null
    union
    select distinct
        o.organisation_key,
        o.source_rank,
        o.label || ': ' || o.name as other_text
    from owned as o
    inner join orgs as g on o.organisation_key = g.organisation_key
    where
        o.source_rank <= 4
        and o.is_newest
        and lower(regexp_replace(trim(o.name), '\s+', ' ', 'g'))
        <> lower(regexp_replace(trim(g.name), '\s+', ' ', 'g'))
),

other_names as (
    select
        organisation_key,
        string_agg(other_text, '; ' order by source_rank, other_text) as other_names
    from other_parts
    group by organisation_key
),

listed as (
    select
        o.organisation_key,
        o.name,
        o.krs,
        o.regon,
        o.nip,
        o.lei,
        r.register_numbers,
        o.country,
        n.other_names,
        n.other_names is not null as registers_differ,
        true as is_current,
        false as is_special,
        o.is_inferred,
        ro.roles
    from orgs as o
    left join registers as r on o.organisation_key = r.organisation_key
    left join other_names as n on o.organisation_key = n.organisation_key
    left join roles as ro on o.organisation_key = ro.organisation_key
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
    registers_differ,
    is_current,
    is_special,
    is_inferred,
    roles
from listed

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
    false as is_inferred,
    null as roles
