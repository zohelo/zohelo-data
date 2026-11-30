{{ config(alias='build_osm_poland', tags=['gold_block']) }}
{# Gold build stage: OpenStreetMap objects per voivodeship (silver.osm_poland_tag_counts, register CD-027, route O49),
   one block per counted tag key (KEYS of ingestion/to_landing/osm_poland/extract.py). Fact kind: stock counts at the
   extract date, frequency D (date_key = the Geofabrik extract date of the release; one snapshot per release, no
   interpolation). Measures (unit osm_objects, one measure_key per key x kind, so one frequency per measure_key):
   osm_poland:<key>:osm_objects:<kind>; breakdown {"value": <value as tagged>}, and the total of the key (is_total,
   breakdown {}) = the sum over all its values (an object carries one value per key). Voivodeships only (TERC code of
   the file): the Geofabrik extracts overlap at the borders, so no Poland total is formed. Values are counts as read; a
   value never seen has no row (never a 0). © OpenStreetMap contributors, ODbL 1.0.
   Long tail (#3266 review): a value gets its own series only when it has at least min_objects objects in Poland for
   that kind at that extract date (the sum over the 16 voivodeship files, which counts border objects twice; used
   only as a threshold, never published). Rarer values (misspellings, `a;b` multi-values, free text such as shop
   names) get no row of their own; their objects stay in the key's total, so the value rows of a key sum to at most
   its total. The threshold is applied per release, so a value can enter or leave between releases. #}
{% set min_objects = 100 %}
with counts as (
    select
        terc,
        extract_date,
        kind,
        tag_key,
        tag_value,
        objects,
        source_version,
        raw_sha256
    from {{ ref('osm_poland_tag_counts') }}
),

kept_values as (
    select
        terc,
        extract_date,
        kind,
        tag_key,
        tag_value,
        objects,
        source_version,
        raw_sha256
    from counts
    qualify sum(objects) over (partition by extract_date, kind, tag_key, tag_value) >= {{ min_objects }}
),

geo_map as (
    select * from {{ ref('poc_map_geography') }}
    where source_system = 'osm_poland'
),

measured as (
    select
        tag_key,
        kind,
        terc,
        extract_date,
        cast(json_object('value', tag_value) as varchar) as breakdown_json,
        false as is_total,
        objects,
        source_version,
        raw_sha256
    from kept_values
    union all
    select
        tag_key,
        kind,
        terc,
        extract_date,
        '{}' as breakdown_json,
        true as is_total,
        sum(objects) as objects,
        max(source_version) as source_version,
        max(raw_sha256) as raw_sha256
    from counts
    group by tag_key, kind, terc, extract_date
)

select
    'osm_poland' as source_system,
    m.tag_key as block_id,
    'OpenStreetMap objects tagged ' || m.tag_key as block_name,
    'osm_poland:' || m.tag_key || ':osm_objects:' || m.kind as measure_key,
    'OpenStreetMap ' || m.kind || 's tagged ' || m.tag_key || ' (objects at the extract date)' as measure_name,
    m.kind as measure_codes,
    'osm_objects' as unit_code,
    'OSM objects' as unit_name,
    m.terc as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'D' as frequency,
    m.extract_date as date_key,
    strftime(m.extract_date, '%Y-%m-%d') as period_label,
    m.breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    m.is_total,
    cast(m.objects as double) as value,
    'ok' as observation_status_key,
    m.source_version,
    m.raw_sha256
from measured as m
left join geo_map as g on m.terc = g.source_code
