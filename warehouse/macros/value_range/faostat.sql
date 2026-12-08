{# FAOSTAT (#2402), Dev trial 43159213097. ghg_emissions: published
   in kt CO2eq, the KPI in Mt CO2e since D33 (÷ 1000); World 54,253,565 kt = 54,253.565 Mt (all sectors without LULUCF,
   2024). area: published in 1000 ha, the KPI in km²
   since D33 (× 10); World land area 13,040,161.55 thousand ha = 130,401,615.5 km². #}
{% macro poc_value_range__faostat() %}
    {{ return({
        'bounds': [
            ['ghg_emissions', '%', '0', '8.2e4'],
            ['area', '%', '0', '2e8'],
        ],
    }) }}
{% endmacro %}
