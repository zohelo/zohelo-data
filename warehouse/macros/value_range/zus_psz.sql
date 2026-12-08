{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): zus_pension_avg 2,253.24 (PL) to 4,204.4 (PL), Poland
   2025-01-01 = 4,204.4. #}
{% macro poc_value_range__zus_psz() %}
    {{ return({
        'bounds': [
            ['zus_pension_avg', '%', '0', '1e4'],
        ],
        'models': [],
    }) }}
{% endmacro %}
