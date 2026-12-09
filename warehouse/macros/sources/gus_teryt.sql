{# GUS TERYT (register PLS-007): Gold registration, decision D34 (docs/source-registration.md). Blocks 'terc' and 'simc'
   (models/gold_stage/poc_build_gus_teryt.sql, #1192): counts of register records per area. #}
{% macro poc_source__gus_teryt() %}
    {{ return({'block_model': 'poc_build_gus_teryt', 'blocks': [
        ['terc', 'GUS TERYT TERC, territorial units (official register)'],
        ['simc', 'GUS TERYT SIMC, localities (official register)'],
    ]}) }}
{% endmacro %}

{# GUS TERYT geography codes. TERYT TERC codes are TERC keys (#2739); 'PL' = Poland (the national counts of the build
   stage). #}
{% macro poc_geography__gus_teryt() %}
gus_teryt as (
    select
        'gus_teryt' as source_system,
        terc_code as source_code,
        'TERC:' || terc_code as geography_key
    from {{ ref('teryt_terc') }}
    union all
    select
        'gus_teryt' as source_system,
        'PL' as source_code,
        'PL' as geography_key
)
{% endmacro %}
