{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): lei_issued 1 (GN) to 342,335 (IN), Poland 2026-12-02
   = 25,520. #}
{% macro poc_value_range__gleif() %}
    {{ return({
        'bounds': [
            ['lei_issued', '%', '0', '1e6'],
        ],
        'models': [],
    }) }}
{% endmacro %}
