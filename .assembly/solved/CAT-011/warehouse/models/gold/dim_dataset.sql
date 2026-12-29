{# Catalogue: one row per dataset (a block a source publishes or the platform holds), from
   gold.coverage. Block ids are normalised as in poc_dim_measure and gold_gus_dbw_build: DBW files lose the
   year inside their number and then the _<year> before _pl, so yearly files collapse to their block; Eurostat ids
   are compared upper-case. A dataset that only gold.dim_measure names (no coverage of it) gets a row from there with
   status 'not in coverage' and no files. Eurostat names come from silver.eurostat_dataflows (name_en), since coverage
   has none. A name that is still empty or is a Landing file name (<version>__<ingested>.<ext>, what coverage records
   for most single-file sources) becomes '<source name_en> · <code>' from gold.source (#2512); any other name stays as
   published. #}
with coverage as (
    select
        source,
        case
            when source = 'gus_dbw'
                then regexp_replace(
                    regexp_replace(block_id, '^([0-9]+_[0-9]+_[0-9]+)_[0-9]{4}(_[0-9]{1,3})_pl$', '\1\2_pl'),
                    '(_[0-9]{4})?_pl$',
                    ''
                )
            when source = 'eurostat' then upper(block_id)
            else block_id
        end as block_id,
        case when source = 'gus_dbw' then regexp_replace(block_name, ' \([0-9]{4}\)$', '') else block_name end
            as block_name,
        status,
        published_version,
        landed_version,
        in_bronze,
        silver_rows,
        checked_at
    from {{ source('gold_coverage', 'coverage') }}
),

dataflows as (
    select
        upper(dataset_id) as code,
        any_value(name_en) as name_en
    from {{ ref('eurostat_dataflows') }}
    group by upper(dataset_id)
),

datasets as (
    select
        source || ':' || block_id as dataset_key,
        source as source_key,
        block_id as code,
        any_value(block_name) as name,
        min(status) as status,
        max(published_version) as published_version,
        max(landed_version) as landed_version,
        bool_and(in_bronze) as in_bronze,
        sum(silver_rows) as silver_rows,
        count(*) as files,
        max(checked_at) as checked_at
    from coverage
    group by source, block_id
    union all
    select
        m.source_system || ':' || m.block_id as dataset_key,
        m.source_system as source_key,
        m.block_id as code,
        any_value(m.block_name) as name,
        'not in coverage' as status,
        null as published_version,
        null as landed_version,
        null as in_bronze,
        null as silver_rows,
        0 as files,
        null as checked_at
    from {{ ref('poc_dim_measure') }} as m
    where
        not exists (
            select 1
            from coverage as c
            where c.source = m.source_system and c.block_id = m.block_id
        )
    group by m.source_system, m.block_id
),

named as (
    select
        d.*,
        case when d.source_key = 'eurostat' then coalesce(nullif(d.name, ''), f.name_en) else d.name end
            as published_name
    from datasets as d
    left join dataflows as f on d.source_key = 'eurostat' and d.code = f.code
)

select
    d.dataset_key,
    d.source_key,
    d.code,
    case
        when
            coalesce(trim(d.published_name), '') = ''
            or regexp_matches(d.published_name, '^[0-9]{8}T[0-9]{6}Z__[0-9]{8}T[0-9]{6}Z\.[a-z0-9]+$')
            then coalesce(nullif(trim(s.name_en), ''), d.source_key) || ' · ' || d.code
        else d.published_name
    end as name,
    d.status,
    d.published_version,
    d.landed_version,
    d.in_bronze,
    d.silver_rows,
    d.files,
    d.checked_at
from named as d
left join {{ ref('source') }} as s on d.source_key = s.source_key
