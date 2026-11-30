{# OpenStreetMap Poland (register CD-027, route O49): number of OSM objects per voivodeship, extract date, kind
   (node, way, relation), tag key of the closed list (ingestion/to_landing/osm_poland/extract.py KEYS) and value as
   tagged, from bronze.osm_poland_tag_counts (every landed release; the newest copy of each voivodeship x extract
   date). Grain: voivodeship x extract_date x kind x tag_key x tag_value. Counts as read from the Geofabrik extract
   of the voivodeship; an object near a border can sit in two extracts (Geofabrik cuts with a buffer), so the
   voivodeships do not add up to Poland. Values as tagged (a value with ';' is kept as one value). © OpenStreetMap
   contributors, ODbL 1.0. #}
with newest as (
    select *
    from {{ source('osm_poland', 'osm_poland_tag_counts') }}
    qualify rank() over (partition by entity, source_version order by ingested_at desc) = 1
)

select
    voivodeship,
    terc,
    cast(extract_date as date) as extract_date,
    release_tag,
    kind,
    tag_key,
    tag_value,
    cast(objects as bigint) as objects,
    cast(objects_read_kind as bigint) as objects_read_kind,
    entity,
    source_version,
    raw_sha256,
    ingested_at
from newest
