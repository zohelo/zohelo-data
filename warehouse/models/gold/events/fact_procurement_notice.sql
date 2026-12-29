{{ config(alias='fact_procurement_notice') }}
{# Gold fact (FAC-07, FACTS-015 part 1): one row per notice of the Polish bulletin (BZP) and of TED, from the clean
   tables silver.uzp_bzp_notices and silver.ted_notices. The buyer's organisation of a BZP notice is the current one
   whose NIP or REGON equals the digits of the printed national id, when exactly one fits; otherwise, and for TED,
   the unknown organisation. TED names no buyer. The area is the voivodeship key ('TERC:<code>', dim_geography) of
   the buyer: '_Z' when none is given, 'PL' when several are; geography_sk is its surrogate key, poc_sk('geography').
   Values and currencies are as published, never converted; the value is empty when none is published. A BZP notice
   and a TED notice of one tender belong together when the printed subject of the BZP notice names the publication
   number of the TED notice; each row then lists the other's key in other_notice_keys. #}
with bzp_digits as (
    select
        n.notice_number,
        regexp_replace(n.organization_national_id, '[^0-9]', '', 'g') as digits
    from {{ ref('uzp_bzp_notices') }} as n
),

current_orgs as (
    select
        o.organisation_sk,
        o.nip,
        o.regon
    from {{ ref('dim_organisation') }} as o
    where o.is_current
),

bzp_fits as (
    select
        d.notice_number,
        count(*) as fits,
        min(o.organisation_sk) as organisation_sk
    from bzp_digits as d
    inner join current_orgs as o
        on
            (length(d.digits) = 10 and d.digits = o.nip)
            or (length(d.digits) in (9, 14) and d.digits = o.regon)
    group by d.notice_number
),

bzp_refs as (
    select
        n.notice_number,
        k.token as publication_number
    from {{ ref('uzp_bzp_notices') }} as n,
        unnest(string_split(regexp_replace(n.order_object, '[^0-9-]+', ' ', 'g'), ' ')) as k (token)
    where regexp_full_match(k.token, '[0-9]{1,8}-[0-9]{4}')
),

links as (
    select distinct
        r.notice_number,
        r.publication_number
    from bzp_refs as r
    inner join {{ ref('ted_notices') }} as t on r.publication_number = t.publication_number
),

bzp_others as (
    select
        l.notice_number,
        list_sort(list('ted_notices:' || l.publication_number)) as other_notice_keys
    from links as l
    group by l.notice_number
),

ted_others as (
    select
        l.publication_number,
        list_sort(list('uzp_bzp:' || l.notice_number)) as other_notice_keys
    from links as l
    group by l.publication_number
),

ted_codes as (
    select
        n.publication_number,
        case when u.code like 'PL9%' then 'PL9' else left(u.code, 4) end as geo_code
    from {{ ref('ted_notices') }} as n, unnest(n.buyer_nuts) as u (code)
    where u.code like 'PL%' and u.code not like 'PLZ%'
),

ted_areas as (
    select
        c.publication_number,
        list_distinct(list(coalesce(g.geography_key, '_X'))) as areas
    from ted_codes as c
    left join {{ ref('poc_map_geography') }} as g
        on c.geo_code = g.source_code and g.source_system = 'ted_notices'
    group by c.publication_number
),

bzp_rows as (
    select
        'uzp_bzp:' || n.notice_number as notice_key,
        n.notice_number,
        'uzp_bzp' as source_system,
        n.publication_date as date_key,
        n.notice_type,
        n.order_object as title,
        n.cpv_codes,
        case
            when n.organization_province is null then '_Z'
            else coalesce(g.geography_key, '_X')
        end as geography_key,
        cast(coalesce(n.contract_value, n.estimated_value) as double) as value,
        case
            when n.contract_value is not null then n.contract_value_currency
            when n.estimated_value is not null then n.estimated_value_currency
        end as currency,
        case
            when n.contract_value is not null then 'contract'
            when n.estimated_value is not null then 'estimated'
        end as value_kind,
        n.organization_name as buyer_name,
        case
            when f.fits = 1 then f.organisation_sk
            else {{ poc_sk('organisation', ["'_U'"]) }}
        end as organisation_sk,
        coalesce(bo.other_notice_keys, cast([] as varchar[])) as other_notice_keys
    from {{ ref('uzp_bzp_notices') }} as n
    left join {{ ref('poc_map_geography') }} as g
        on n.organization_province = g.source_code and g.source_system = 'uzp_bzp'
    left join bzp_fits as f on n.notice_number = f.notice_number
    left join bzp_others as bo on n.notice_number = bo.notice_number
),

ted_rows as (
    select
        'ted_notices:' || n.publication_number as notice_key,
        n.publication_number as notice_number,
        'ted_notices' as source_system,
        n.publication_date as date_key,
        n.notice_type,
        cast(null as varchar) as title,
        n.cpv_codes,
        case
            when a.areas is null then '_Z'
            when len(a.areas) = 1 then a.areas[1]
            else 'PL'
        end as geography_key,
        cast(n.estimated_value as double) as value,
        case when n.estimated_value is not null then n.estimated_value_currency end as currency,
        case when n.estimated_value is not null then 'estimated' end as value_kind,
        cast(null as varchar) as buyer_name,
        {{ poc_sk('organisation', ["'_U'"]) }} as organisation_sk,
        coalesce(to.other_notice_keys, cast([] as varchar[])) as other_notice_keys
    from {{ ref('ted_notices') }} as n
    left join ted_areas as a on n.publication_number = a.publication_number
    left join ted_others as to on n.publication_number = to.publication_number
)

select
    b.*,
    {{ poc_sk('geography', ["geography_key"]) }} as geography_sk
from (
    select * from bzp_rows
    union all
    select * from ted_rows
) as b
