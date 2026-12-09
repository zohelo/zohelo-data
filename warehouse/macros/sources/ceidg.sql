{# ceidg (register PLG-014, #3049): Gold registration, decision D34 (docs/source-registration.md). Block 'entries'
   (models/gold_stage/poc_build_ceidg.sql). #}
{% macro poc_source__ceidg() %}
    {{ return({'block_model': 'poc_build_ceidg', 'blocks': [['entries', 'CEIDG: entries of the business register by voivodeship and status']]}) }}
{% endmacro %}

{# CEIDG area codes (set by the extractor, ingestion/to_landing/ceidg/): PL = no voivodeship filter, else the two-digit
   TERC code of the voivodeship whose name the API filters by. Static, so the map does not read CEIDG Silver. #}
{% macro poc_geography__ceidg() %}
ceidg as (
    select
        'ceidg' as source_system,
        'PL' as source_code,
        g.geography_key
    from geo as g
    where g.iso2 = 'PL' and g.level_name = 'country'
    union all
    select
        'ceidg' as source_system,
        left(g.terc_code, 2) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'wojewodztwo'
)
{% endmacro %}
