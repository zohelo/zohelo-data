{# ECB (#2758): the ECB's HICP is Eurostat's HICP republished (TITLE_COMPL "Statistical Office of the European
   Commission (Eurostat)"), so it takes Eurostat's bound; EUR/PLN monthly average 4.3813 in 2026-10 and daily
   4.0712-4.4038 since 1999 (EXR, Dev trial 43099368908), NBP's bound (moved from tests/metrics_value_range.sql). #}
{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): bond_yield_10y -0.65 (DE) to 29.24 (GR), Poland
   2026-10-01 = 6.32; ecb_deposit_rate -0.5 (EUROSTAT:EA) to 4 (EUROSTAT:EA); m3_growth -1.26573 (EUROSTAT:EA) to
   12.5572 (EUROSTAT:EA). #}
{% macro poc_value_range__ecb() %}
    {{ return({
        'bounds': [
            ['inflation', '%', '-100', '3000'],
            ['fx_rate', '%', '0', '100000'],
            ['bond_yield_10y', '%', '-2', '100'],
            ['ecb_deposit_rate', '%', '-1', '10'],
            ['m3_growth', '%', '-5', '50'],
        ],
        'models': [
            'poc_metrics_inflation',
            'poc_metrics_fx_rate',
        ],
    }) }}
{% endmacro %}
