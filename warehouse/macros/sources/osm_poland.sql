{# OpenStreetMap Poland (register CD-027): Gold blocks of models/gold_stage/poc_build_osm_poland.sql, one per counted tag key
   (KEYS of ingestion/to_landing/osm_poland/extract.py). D34 registration (docs/source-registration.md). #}
{% macro poc_source__osm_poland() %}
    {% set keys = ['amenity', 'building', 'craft', 'emergency', 'healthcare', 'highway', 'historic', 'landuse', 'leisure',
                   'man_made', 'natural', 'office', 'power', 'public_transport', 'railway', 'shop', 'sport', 'tourism'] %}
    {% set blocks = [] %}
    {% for key in keys %}
        {% do blocks.append([key, 'OpenStreetMap objects tagged ' ~ key]) %}
    {% endfor %}
    {{ return({'block_model': 'poc_build_osm_poland', 'blocks': blocks}) }}
{% endmacro %}

{% macro poc_geography__osm_poland() %}
-- OpenStreetMap Poland: the 2-digit TERC code of the voivodeship of each Geofabrik extract, matched to the TERYT
-- voivodeships of dim_geography (a static rule, no Silver table read).
osm_poland as (
    select
        'osm_poland' as source_system,
        g.terc_code as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'wojewodztwo'
)
{% endmacro %}
