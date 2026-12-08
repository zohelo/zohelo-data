{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): gdp_per_capita_pps 816.307 (BI) to 137,948 (LU),
   Poland 2021-01-01 = 40,022.8; price_level_index 26.3572 (AF) to 197.814 (BM), Poland 2021-01-01 = 70.7217. #}
{% macro poc_value_range__world_bank_icp() %}
    {{ return({
        'bounds': [
            ['gdp_per_capita_pps', '%', '0', '5e5'],
            ['price_level_index', '%', '0', '500'],
        ],
        'models': [],
    }) }}
{% endmacro %}
