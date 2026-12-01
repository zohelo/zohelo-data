{# cez_ari (register PLS-039; #3479): Gold registration, decision D34 (docs/source-registration.md). One block of
   models/gold/poc_build_cez_ari.sql: ari (medical events for acute respiratory infections by powiat, ISO week and age
   group). Geography from geo only (the map never waits for the source's Silver table): the 4-digit TERYT powiat code
   (Silver pads the file's 3-digit codes) → its powiat; a code no longer in TERYT stays unmatched (_X). #}
{% macro poc_source__cez_ari() %}
    {{ return({
        'block_model': 'poc_build_cez_ari',
        'blocks': [
            ['ari', 'Centrum e-Zdrowia: outpatient medical events for acute respiratory infections (powiat, week, age group)'],
        ],
    }) }}
{% endmacro %}

{% macro poc_geography__cez_ari() %}
cez_ari as (
    select
        'cez_ari' as source_system,
        left(g.terc_code, 4) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'powiat'
)
{% endmacro %}
