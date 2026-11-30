{# ceidg (#3049): active CEIDG entries, Poland 2,641,996 on 30 Nov 2026 (Dev probe 46423647984), mazowieckie 378,432;
   no metrics model yet, so the bound is documentation only (docs/source-registration.md "Value ranges"). #}
{% macro poc_value_range__ceidg() %}
    {{ return({
        'bounds': [
            ['ceidg_active_entries', 'ceidg:entries:entries:AKTYWNY', '1', '5e6'],
        ],
        'models': [],
    }) }}
{% endmacro %}
