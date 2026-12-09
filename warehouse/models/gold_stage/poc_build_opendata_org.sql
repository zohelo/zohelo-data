{{ config(alias='build_opendata_org', tags=['gold_block']) }}
{# Gold build stage (EX-005, opendata_org): counts of the OpenData.org (BrightQuery) Senzing snapshot, an entity
   snapshot like GLEIF's (poc_build_gleif). Three measures, one per Silver table: organizations (COMPANY records),
   business contacts (PEOPLE_BUSINESS records) and locations (LOCATION records), each counted per country of the
   address (ADDR_COUNTRY, ISO alpha-2 or alpha-3 through map_geography; unmatched or missing codes stay `_X` with
   the code kept, `_U` when the record has none). One breakdown per measure, as published (trimmed only), with its
   `_T` total: the state of the address (organizations, locations) or the contact's role (business contacts);
   `_U` = not stated. No names, addresses, LinkedIn URLs or other person fields reach Gold: only counts.
   Date = the day of the newest snapshot version in the table (frequency D): Silver holds the newest copy of
   every member file (#875), so while a new snapshot is loading, a count mixes two snapshots' files. #}
with records as (
    select
        'organizations' as block_id,
        nullif(trim(address_country), '') as country_code,
        coalesce(nullif(trim(address_state), ''), '_U') as breakdown_code,
        source_version,
        raw_sha256
    from {{ source('silver_entities', 'opendata_organizations') }}
    union all
    select
        'people' as block_id,
        nullif(trim(address_country), '') as country_code,
        coalesce(nullif(trim(role), ''), '_U') as breakdown_code,
        source_version,
        raw_sha256
    from {{ source('silver_entities', 'opendata_people') }}
    union all
    select
        'locations' as block_id,
        nullif(trim(address_country), '') as country_code,
        coalesce(nullif(trim(address_state), ''), '_U') as breakdown_code,
        source_version,
        raw_sha256
    from {{ source('silver_entities', 'opendata_locations') }}
),

geo_map as (
    select * from {{ ref('poc_map_geography') }}
    where source_system = 'opendata_org'
),

-- alpha-2 and alpha-3 codes of one country meet in one geography_key before counting; unmatched codes stay apart
located as (
    select
        r.block_id,
        coalesce(g.geography_key, '_X') as geography_key,
        coalesce(g.geography_key, '_X:' || coalesce(r.country_code, '_U')) as area_key,
        coalesce(r.country_code, '_U') as geo_code,
        r.breakdown_code
    from records as r
    left join geo_map as g on r.country_code = g.source_code
),

counted as (  -- the breakdown alone and its total
    select
        block_id,
        area_key,
        any_value(geography_key) as geography_key,
        min(geo_code) as geo_code,
        breakdown_code,
        count(*) as records
    from located
    group by block_id, area_key, breakdown_code
    union all
    select
        block_id,
        area_key,
        any_value(geography_key) as geography_key,
        min(geo_code) as geo_code,
        '_T' as breakdown_code,
        count(*) as records
    from located
    group by block_id, area_key
),

snapshot as (
    select
        block_id,
        max(source_version) as source_version,
        any_value(raw_sha256) as raw_sha256
    from records
    group by block_id
),

measures as (
    select *
    from (
        values
        ('organizations', 'OpenData.org organizations', 'Organizations (COMPANY records)', 'organizations', 'state'),
        ('people', 'OpenData.org business contacts', 'Business contacts (PEOPLE_BUSINESS records)', 'persons', 'role'),
        ('locations', 'OpenData.org locations', 'Locations (LOCATION records)', 'locations', 'state')
    ) as t (block_id, block_name, measure_name, unit_code, breakdown_name)
),

dated as (
    select
        block_id,
        source_version,
        raw_sha256,
        cast(coalesce(
            try_strptime(source_version, '%Y%m%dT%H%M%SZ'),
            try_cast(source_version as timestamp)
        ) as date) as date_key
    from snapshot
)

select
    'opendata_org' as source_system,
    c.block_id,
    m.block_name,
    'opendata_org:' || c.block_id as measure_key,
    m.measure_name,
    c.block_id as measure_codes,
    m.unit_code,
    m.unit_code as unit_name,
    c.geo_code as geography_source_code,
    c.geography_key,
    'D' as frequency,
    d.date_key,
    cast(d.date_key as varchar) as period_label,
    cast(json_object(m.breakdown_name, c.breakdown_code) as varchar) as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    c.breakdown_code = '_T' as is_total,
    cast(c.records as double) as value,
    'ok' as observation_status_key,
    d.source_version,
    d.raw_sha256
from counted as c
inner join measures as m on c.block_id = m.block_id
inner join dated as d on c.block_id = d.block_id
