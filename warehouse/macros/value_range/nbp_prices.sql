{# NBP core inflation and inflation expectations (#3451, #3452): Poland. Core measures are indices with the same month
   of the previous year = 100: about 98 to 112 since 2001 (layout probe 46538497566: January 2001 CPI 107.4, net of food
   and energy 106.9); the bounds 90-130 catch a rate stored as an index or the other way round. The balance statistic B
   = (E1 + 1/2 E2) - (1/2 E4 + E5) lies between -100 and 100 by its formula (2008Q3: 28.3). core_inflation is also
   registered by eurostat; the bounds are checked by tests/kpi_value_range.sql once the KPI is defined
   (semantic_models/kpi/). #}
{% macro poc_value_range__nbp_prices() %}
    {{ return({
        'bounds': [
            ['core_inflation', '%', '90', '130'],
            ['core_inflation_net_administered', '%', '90', '130'],
            ['core_inflation_net_volatile', '%', '90', '130'],
            ['core_inflation_trimmed_mean', '%', '90', '130'],
            ['inflation_expectations_firms', '%', '-100', '100'],
        ],
    }) }}
{% endmacro %}
