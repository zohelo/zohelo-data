{# cez_open_data (registers PLS-036, PLS-037; #3436, #3437): Gold registration, decision D34
   (docs/source-registration.md). Two blocks of models/gold/poc_build_cez_open_data.sql: vaccinations (PLS-036) and
   prescriptions (PLS-037). Geography from geo only (the map never waits for the source's Silver tables): the 4-digit
   TERYT powiat code of the COVID-19 file → its powiat (a code no longer in TERYT stays unmatched, _X), the
   voivodeship name in capitals as published → its voivodeship (TERYT names, upper-cased), PL → Poland. #}
{% macro poc_source__cez_open_data() %}
    {{ return({
        'block_model': 'poc_build_cez_open_data',
        'blocks': [
            ['vaccinations', 'Centrum e-Zdrowia: vaccinations in pharmacies (COVID-19, influenza, staff types)'],
            ['prescriptions', 'Centrum e-Zdrowia: pharmaceutical prescriptions (voivodeship and status, ATC code)'],
        ],
    }) }}
{% endmacro %}

{# The published measures: block, unit as published (counts), name. Definitions: models/gold/_cez_open_data.yml. #}
{% macro poc_cez_open_data_measures() %}
    select * from (
        values
        ('covid_persons', 'vaccinations', 'persons', 'persons',
            'Persons vaccinated against COVID-19 in pharmacies, by day (Centrum e-Zdrowia)'),
        ('flu_persons', 'vaccinations', 'persons', 'persons',
            'Persons vaccinated against influenza in pharmacies, by day (Centrum e-Zdrowia)'),
        ('covid_vaccinations', 'vaccinations', 'vaccinations', 'vaccinations',
            'COVID-19 vaccinations by staff type and provider type (Centrum e-Zdrowia)'),
        ('flu_vaccinations', 'vaccinations', 'vaccinations', 'vaccinations',
            'Influenza vaccinations by staff type and provider type (Centrum e-Zdrowia)'),
        ('covid_staff', 'vaccinations', 'persons', 'persons',
            'Medical staff who vaccinated against COVID-19, by staff type and provider type (Centrum e-Zdrowia)'),
        ('flu_staff', 'vaccinations', 'persons', 'persons',
            'Medical staff who vaccinated against influenza, by staff type and provider type (Centrum e-Zdrowia)'),
        ('rx_voivodeship', 'prescriptions', 'prescriptions', 'prescriptions',
            'Pharmaceutical prescriptions issued in pharmacies, by voivodeship and status (Centrum e-Zdrowia)'),
        ('rx_atc', 'prescriptions', 'prescriptions', 'prescriptions',
            'Pharmaceutical prescriptions issued in pharmacies, by ATC code (Centrum e-Zdrowia)')
    ) as t (measure_code, block_id, unit_code, unit_name, measure_name)
{% endmacro %}

{% macro poc_geography__cez_open_data() %}
cez_open_data as (
    select
        'cez_open_data' as source_system,
        left(g.terc_code, 4) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'powiat'
    union all
    select
        'cez_open_data' as source_system,
        upper(g.name_pl) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'wojewodztwo'
    union all
    select
        'cez_open_data' as source_system,
        'PL' as source_code,
        'PL' as geography_key
)
{% endmacro %}
