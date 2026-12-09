{# un_sdg (register GL-018): Gold registration, decision D34 (docs/source-registration.md). Block 'sdg_observations'
   (models/gold_stage/poc_build_un_sdg.sql). breakdown_dataset: the combination dimension's dataset is the measure
   (`un_sdg:sdg_observations:<Units>:<SeriesCode>`): the block holds 40 breakdown dimensions, each SDG series at most
   eight (P3 PR 3 trial 48410506015; #3649). If a release pushes a series above eight, the deferred member bridge is
   built for the dbt tables; the slot columns are not widened. #}
{% macro poc_source__un_sdg() %}
    {{ return({
        'block_model': 'poc_build_un_sdg',
        'blocks': [['sdg_observations', 'UN Global SDG Indicators Database']],
        'breakdown_dataset': 'measure_key',
    }) }}
{% endmacro %}

{# Areas by UN M49 code as the SDG database publishes it (no leading zeros): the 27 EU countries, the only areas Silver
   holds (poc_m49_eu27). Static, so the shared map reads no SDG Silver table. #}
{% macro poc_geography__un_sdg() %}
un_sdg_m49 as ({{ poc_m49_eu27() }}),

un_sdg as (
    select
        'un_sdg' as source_system,
        cast(cast(m49 as integer) as varchar) as source_code,
        iso2 as geography_key
    from un_sdg_m49
)
{% endmacro %}
