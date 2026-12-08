{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): gg_debt_gdp 37.0787 (PL) to 64.5279 (PL), Poland
   2026-04-01 = 64.5279. #}
{% macro poc_value_range__mf_public_debt() %}
    {{ return({
        'bounds': [
            ['gg_debt_gdp', '%', '0', '200'],
        ],
        'models': [],
    }) }}
{% endmacro %}
