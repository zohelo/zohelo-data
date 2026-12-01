{# cez_ari (#3479): medical events for acute respiratory infections in one powiat, ISO week and age group 0 to 9,747
   (Warszawa, powiat 1465, week 2022-49, age 0-4; all medical events in one cell at most 26,302; Dev trial
   46569051594); 0 is a published value (7,463 cells). No metrics model yet (weekly data has no curated fact model),
   so the bound is documentation only (docs/source-registration.md "Value ranges"). #}
{% macro poc_value_range__cez_ari() %}
    {{ return({
        'bounds': [
            ['ari_outpatient_events', 'cez_ari:ari:medical_events:ari_events', '0', '3e4'],
        ],
        'models': [],
    }) }}
{% endmacro %}
