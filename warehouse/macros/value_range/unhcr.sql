{# UNHCR (#2415): persons; highest refugees 4,404,995 (all asylum countries 1951-2025, Dev trial 43282453427).
   The bound is checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/). #}
{% macro poc_value_range__unhcr() %}
    {{ return({
        'bounds': [
            ['refugees_hosted', '%', '0', '2e7'],
        ],
    }) }}
{% endmacro %}
