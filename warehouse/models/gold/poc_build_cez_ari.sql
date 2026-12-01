{{ config(alias='build_cez_ari', tags=['gold_block']) }}
{# Gold build stage: Centrum e-Zdrowia ARI report (silver.cez_ari_weekly; register PLS-039, dane.gov.pl dataset 3413).
   Block ari, one measure: ari_events = medical events reported for acute respiratory infections (lb_zdarzen_med_ari,
   the report's outpatient consultations) by powiat and ISO week (frequency W, date_key = the week's Monday, D35),
   breakdown {"age_group"} (18 groups as published, two spreadsheet-mangled labels mapped back in Silver).
   measure_key cez_ari:ari:medical_events:ari_events. Values and unit as published (D33); published zeros are kept.
   Not in Gold: all medical events (lb_zdarzen_med) stay in Silver only (both counts would be about 1.46 M rows here),
   and a cell whose text is not an integer (status unparsed; none in the file). A cell the file lacks has no row. No
   total is derived: the file has no all-ages row, and a sum is an own calculation. #}
with obs as (
    select
        period_label,
        week_start,
        area_code,
        age_group,
        ari_events,
        raw_sha256,
        source_version
    from {{ ref('cez_ari_weekly') }}
    where ari_events_status = 'ok'
),

geo_map as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'cez_ari'
)

select
    'cez_ari' as source_system,
    'ari' as block_id,
    'Centrum e-Zdrowia: outpatient medical events for acute respiratory infections (powiat, week, age group)'
        as block_name,
    'cez_ari:ari:medical_events:ari_events' as measure_key,
    'Outpatient medical events for acute respiratory infections, by powiat, week and age group (Centrum e-Zdrowia)'
        as measure_name,
    'ari_events' as measure_codes,
    'medical_events' as unit_code,
    'medical events' as unit_name,
    o.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'W' as frequency,
    o.week_start as date_key,
    o.period_label,
    cast(to_json({ 'age_group': o.age_group }) as varchar) as breakdown_json,
    cast(to_json({ 'age_group': o.age_group }) as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    cast(o.ari_events as double) as value,
    'ok' as observation_status_key,
    o.source_version,
    o.raw_sha256
from obs as o
left join geo_map as g on o.area_code = g.source_code
