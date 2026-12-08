{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): vat_whitelist_entries 3,693,394 (PL) to 3,696,401
   (PL), Poland 2026-12-05 = 3,696,401. #}
{% macro poc_value_range__mf_biala_lista() %}
    {{ return({
        'bounds': [
            ['vat_whitelist_entries', '%', '0', '1e7'],
        ],
        'models': [],
    }) }}
{% endmacro %}
