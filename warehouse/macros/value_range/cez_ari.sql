{# cez_ari (#3479): medical events for acute respiratory infections in one powiat, ISO week and age group 0 to
   MAX_ARI (BOUND_EVIDENCE, Dev trial TRIAL_RUN); 0 is a published value. No metrics model yet (weekly data
   has no fact model), so the bound is documentation only (docs/source-registration.md "Value ranges"). #}
{% macro poc_value_range__cez_ari() %}
    {{ return({
        'bounds': [
            ['ari_outpatient_events', 'cez_ari:ari:medical_events:ari_events', '0', '5e4'],
        ],
        'models': [],
    }) }}
{% endmacro %}
