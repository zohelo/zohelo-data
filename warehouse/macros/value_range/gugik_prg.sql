{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): area 3.32 (TERC:2801021) to 35,558.6 (TERC:14). #}
{% macro poc_value_range__gugik_prg() %}
    {{ return({
        'bounds': [
            ['area', '%', '0', '1e5'],
        ],
        'models': [],
    }) }}
{% endmacro %}
