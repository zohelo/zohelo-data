{# cez_care_reports (register PLS-040; #3516): Gold registration, decision D34 (docs/source-registration.md). Two
   blocks of models/gold_stage/poc_build_cez_care_reports.sql: mz06 (school-nurse tables) and mz11 (outpatient-care
   tables). Geography from geo only (the map never waits for the source's Silver table): the 4-digit TERYT powiat
   code → its powiat (a code no longer in TERYT stays unmatched, _X), the voivodeship name in capitals as published →
   its voivodeship (TERYT names, upper-cased), PL → Poland. #}
{% macro poc_source__cez_care_reports() %}
    {{ return({
        'block_model': 'poc_build_cez_care_reports',
        'blocks': [
            ['mz06', 'Centrum e-Zdrowia: health care of school pupils (MZ-06)'],
            ['mz11', 'Centrum e-Zdrowia: outpatient care statements (MZ-11)'],
        ],
    }) }}
{% endmacro %}

{% macro poc_geography__cez_care_reports() %}
cez_care_reports as (
    select
        'cez_care_reports' as source_system,
        left(g.terc_code, 4) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'powiat'
    union all
    select
        'cez_care_reports' as source_system,
        upper(g.name_pl) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'wojewodztwo'
    union all
    select
        'cez_care_reports' as source_system,
        'PL' as source_code,
        'PL' as geography_key
)
{% endmacro %}
