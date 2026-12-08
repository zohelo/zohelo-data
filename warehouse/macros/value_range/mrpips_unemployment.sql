{# MRPiPS (#2778): persons, Poland and voivodeships, end of month (moved from
   tests/metrics_value_range.sql). #}
{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): registered_unemployment_rate 1 (TERC:2469) to 26.1
   (TERC:1430), Poland 2026-09-01 = 5.8. #}
{% macro poc_value_range__mrpips_unemployment() %}
    {{ return({
        'bounds': [
            ['registered_unemployed', '%', '0', '5e6'],
            ['registered_unemployment_rate', '%', '0', '100'],
        ],
        'models': [
            'poc_metrics_registered_unemployed',
        ],
    }) }}
{% endmacro %}
