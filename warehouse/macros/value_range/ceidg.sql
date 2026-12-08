{# ceidg (#3049): active CEIDG entries, Poland 2,641,996 on 30 Nov 2026 (Dev probe 46423647984), mazowieckie 378,432;
   checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/). #}
{% macro poc_value_range__ceidg() %}
    {{ return({
        'bounds': [
            ['ceidg_active_entries', 'ceidg:entries:entries:AKTYWNY', '1', '5e6'],
        ],
    }) }}
{% endmacro %}
