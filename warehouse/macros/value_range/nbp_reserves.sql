{# NBP official reserve assets and the reserves template (#3457, #3458): Poland, layout probe 46549148928.
   Official reserve assets, EUR million, month ends: 20,399.1 (January 1998) to 266,776.6 (October 2026); the bounds
   1e4-1e6 catch a value in units or in billions. Monetary gold, million fine troy ounces: 3.31 (January 2017) to
   22.184 (October 2026); the bounds 1-100 catch tonnes or ounces in units. Predetermined drains on loans, securities
   and deposits (net, negative as printed), EUR million: -12,312 (April 2019) to -3,356 (April 2017); bounds -1e5 to
   1e4. The bounds are
   checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/). #}
{% macro poc_value_range__nbp_reserves() %}
    {{ return({
        'bounds': [
            ['official_reserve_assets', 'nbp_reserves:reserve_assets:mln_eur:total_m', '1e4', '1e6'],
            ['monetary_gold_volume', 'nbp_reserves:reserves_liquidity:mln_troy_oz:i_a_4_volume', '1', '100'],
            ['reserves_predetermined_drains', 'nbp_reserves:reserves_liquidity:mln_eur:ii_1_total', '-1e5', '1e4'],
        ],
    }) }}
{% endmacro %}
