{# World Bank IDS (#2931): published in current US$, metrics in million US$ (D33, ÷ 1,000,000); highest is the
   low- and middle-income group in 2025: stocks 9,445,018, debt service 1,398,784 (Dev trial 43310863075). A value
   left in US$ passes the bound for every economy with more than 30 (10) million US$. Moved from
   tests/metrics_value_range.sql. #}
{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): external_debt_gni 0 (GW) to 1,343.27 (LR);
   external_debt_service_exports 0 (ST) to 156.858 (NI); external_debt_service_gni 0 (ST) to 102.222 (GY). #}
{% macro poc_value_range__world_bank_ids() %}
    {{ return({
        'bounds': [
            ['external_debt_stocks', '%', '0', '3e7'],
            ['external_debt_service', '%', '0', '1e7'],
            ['external_debt_gni', '%', '0', '5000'],
            ['external_debt_service_exports', '%', '0', '500'],
            ['external_debt_service_gni', '%', '0', '500'],
        ],
        'models': [
            'poc_metrics_external_debt_stocks',
            'poc_metrics_external_debt_service',
        ],
    }) }}
{% endmacro %}
