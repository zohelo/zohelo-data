{# sw_statistics (#3428): persons held, Poland, 67,894 to 72,853 in the monthly workbooks read by the probes (Dev runs
   46468246922, 46468688690; September 2020 to October 2026); occupancy of residential wards 83.8 to 88.3 % there.
   No metrics models yet, so the bounds are documentation only (docs/source-registration.md "Value ranges"). #}
{% macro poc_value_range__sw_statistics() %}
    {{ return({
        'bounds': [
            ['prison_population', 'sw_statistics:t1_population:persons:total', '1', '2e5'],
            ['prison_occupancy_rate', 'sw_statistics:t4_capacity:pct:occupancy_residential', '0', '150'],
        ],
        'models': [],
    }) }}
{% endmacro %}
