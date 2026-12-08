{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): exports_goods 3.864 (MT) to 26,275,141 (WB:WLD),
   Poland 2025-01-01 = 413,895; exports_services 2,466.72 (LV) to 9,678,582 (WB:WLD), Poland 2025-01-01 = 130,450;
   fdi_inflow -303,860 (LU) to 2,222,712 (WB:WLD), Poland 2025-01-01 = 13,914.9. #}
{% macro poc_value_range__unctad() %}
    {{ return({
        'bounds': [
            ['exports_goods', '%', '0', '1e8'],
            ['exports_services', '%', '0', '2e7'],
            ['fdi_inflow', '%', '-1e6', '5e6'],
        ],
        'models': [],
    }) }}
{% endmacro %}
