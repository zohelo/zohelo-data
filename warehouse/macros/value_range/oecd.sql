{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): business_confidence_oecd 83.7058 (TR) to 109.838
   (TR), Poland 2026-10-01 = 99.5872; cli_oecd 67.0084 (IN) to 112.364 (TR); consumer_confidence_oecd 89.3918 (LT)
   to 108.674 (TR), Poland 2026-10-01 = 100.307. #}
{% macro poc_value_range__oecd() %}
    {{ return({
        'bounds': [
            ['business_confidence_oecd', '%', '0', '500'],
            ['cli_oecd', '%', '0', '500'],
            ['consumer_confidence_oecd', '%', '0', '500'],
        ],
        'models': [],
    }) }}
{% endmacro %}
