{# sw_statistics (register PLG-032, #3428): Gold registration, decision D34 (docs/source-registration.md). Block
   'monthly' (models/gold_stage/poc_build_sw_statistics.sql); every table is national (districts are a breakdown), so the
   one code 'PL' maps to Poland (a static list: the map never waits for the source's Silver table). #}
{% macro poc_source__sw_statistics() %}
    {{ return({'block_model': 'poc_build_sw_statistics', 'blocks': [['monthly', 'Prison Service monthly statistics (persons held, districts, capacity)']]}) }}
{% endmacro %}

{% macro poc_geography__sw_statistics() %}
sw_statistics as (
    select
        'sw_statistics' as source_system,
        'PL' as source_code,
        'PL' as geography_key
)
{% endmacro %}
