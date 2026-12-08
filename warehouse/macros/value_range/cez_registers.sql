{# Centrum e-Zdrowia registers (#3499, #3500, #3501), Dev probe 46594684256: Poland is the largest area, 13,697 active
   pharmacies (30 Nov 2026), 23,040 medicinal products and 364 active wholesalers (29 Nov 2026); a count above
   50,000, 100,000 or 5,000 is a reading error, not growth. The bounds are
   checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/). #}
{% macro poc_value_range__cez_registers() %}
    {{ return({
        'bounds': [
            ['active_pharmacies', 'cez_registers:pharmacies:facilities:active_pharmacies', '0', '5e4'],
            ['medicinal_products_registered', 'cez_registers:medicinal_products:medicinal_products:listed', '0', '1e5'],
            ['active_pharmaceutical_wholesalers', 'cez_registers:wholesalers:facilities:active_wholesalers', '0', '5e3'],
        ],
    }) }}
{% endmacro %}
