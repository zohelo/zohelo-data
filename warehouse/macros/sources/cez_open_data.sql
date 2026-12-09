{# cez_open_data (registers PLS-036, PLS-037, PLS-038; #3436, #3437, #3478): Gold registration, decision D34
   (docs/source-registration.md). Three blocks of models/gold_stage/poc_build_cez_open_data.sql: vaccinations (PLS-036),
   prescriptions (PLS-037) and covid (PLS-038). Geography from geo only (the map never waits for the source's Silver
   tables): the 4-digit TERYT powiat code → its powiat (a code no longer in TERYT stays unmatched, _X), the voivodeship
   name in capitals as published → its voivodeship (TERYT names, upper-cased), the 2-digit TERYT voivodeship code →
   its voivodeship, g + the first six digits of a TERYT gmina code → its gmina (types 1, 2, 3: one per six-digit
   code; the type digit changed for gminas that became urban-rural after the 2022 file, so the build stage joins a
   7-digit code by its first six), PL → Poland. #}
{% macro poc_source__cez_open_data() %}
    {{ return({
        'block_model': 'poc_build_cez_open_data',
        'blocks': [
            ['vaccinations', 'Centrum e-Zdrowia: vaccinations in pharmacies (COVID-19, influenza, staff types)'],
            ['prescriptions', 'Centrum e-Zdrowia: pharmaceutical prescriptions (voivodeship and status, ATC code)'],
            ['covid', 'Centrum e-Zdrowia: COVID-19 archive (cases and deaths by day, vaccination coverage by gmina)'],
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
            'Pharmaceutical prescriptions issued in pharmacies, by ATC code (Centrum e-Zdrowia)'),
        ('covid_cases', 'covid', 'persons', 'persons',
            'COVID-19 cases (persons with a positive test) reported on the day (Centrum e-Zdrowia, Ministry of Health)'),
        ('covid_deaths', 'covid', 'persons', 'persons',
            'Deaths of persons with COVID-19 reported on the day (Centrum e-Zdrowia, Ministry of Health)'),
        ('coverage_population', 'covid', 'persons', 'persons',
            'Population of the gmina used for COVID-19 vaccination coverage (Centrum e-Zdrowia)'),
        ('first_dose_persons', 'covid', 'persons', 'persons',
            'Residents vaccinated against COVID-19 with at least a first dose, by age band (Centrum e-Zdrowia)'),
        ('full_persons', 'covid', 'persons', 'persons',
            'Residents fully vaccinated against COVID-19, by age band (Centrum e-Zdrowia)'),
        ('first_dose_share', 'covid', 'pct_population', '% of population',
            'Share of residents vaccinated against COVID-19 with at least a first dose (Centrum e-Zdrowia)'),
        ('full_share', 'covid', 'pct_population', '% of population',
            'Share of residents fully vaccinated against COVID-19 (Centrum e-Zdrowia)')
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
        left(g.terc_code, 2) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'wojewodztwo'
    union all
    select
        'cez_open_data' as source_system,
        'g' || left(g.terc_code, 6) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'gmina' and length(g.terc_code) = 7 and right(g.terc_code, 1) in ('1', '2', '3')
    union all
    select
        'cez_open_data' as source_system,
        'PL' as source_code,
        'PL' as geography_key
)
{% endmacro %}
