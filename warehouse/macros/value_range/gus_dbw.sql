{# GUS DBW (moved from tests/metrics_value_range.sql). gdp_current_prices: million PLN, Poland only; 2025 =
   3.915e6 (1038_16_105_4; Eurostat CP_MNAC PL is the same order). unemployment_rate: percent of the labour force
   (LFS/BAEL); 1514_1360_95_3 1.3-6.5 (#2788). gdp_volume_growth: an index, previous period or same quarter of the
   previous year = 100 (rate = value - 100); Poland published 92.6-111.2 (1038_16_389_3) and 98.0-106.9 (1038_16_92_4),
   #2788. industrial_production and construction_output: index, same month a year earlier = 100. median_wage: PLN.
   price_m2_secondary: PLN per m2; 2,202 the lowest (Dev trial 43093114523). The bounds from industrial_production on
   came with the slice needs-block rows (#2743). #}
{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): activity_rate 51.2 (TERC:18) to 68.5 (NUTS:PL91),
   Poland 2026-01-01 = 58.7; average_gross_wage 2,835.65 (TERC:28) to 11,502 (TERC:14), Poland 2026-09-01 =
   9,266.48; consumer_confidence -45.5 (PL) to 10.2 (PL), Poland 2026-10-01 = -14; cpi_annual_rate 98.4 (PL) to
   118.4 (PL), Poland 2026-10-01 = 103.5; employment_rate 49.3 (TERC:18) to 67.1 (NUTS:PL91), Poland 2026-01-01 =
   56.8; gdp_qoq_sa 91 (PL) to 106.6 (PL), Poland 2026-07-01 = 100.8; gdp_regional_growth 95.3 (TERC:18) to 110.1
   (TERC:24), Poland 2024-01-01 = 103; nominal_wage_growth 93.1 (TERC:02) to 128.3 (TERC:24), Poland 2026-09-01 =
   105.9; real_wage_growth 94.8 (PL) to 111.8 (PL), Poland 2026-10-01 = 102.4; registered_unemployment_rate 1
   (TERC:2469) to 39.3 (TERC:1430), Poland 2026-09-01 = 5.8; retail_sales 77.1 (PL) to 121.1 (PL), Poland 2026-09-01
   = 103.3. #}
{% macro poc_value_range__gus_dbw() %}
    {{ return({
        'bounds': [
            ['population', '%', '0', '5e7'],
            ['gdp_current_prices', '%', '0', '3e7'],
            ['unemployment_rate', '%', '0', '60'],
            ['gdp_volume_growth', '%', '50', '200'],
            ['industrial_production', '%', '1', '300'],
            ['construction_output', '%', '1', '300'],
            ['median_wage', '%', '500', '1e5'],
            ['price_m2_secondary', '%', '300', '1e5'],
            ['arope_rate', '%', '0', '100'],
            ['long_term_unemployment', '%', '0', '100'],
            ['registered_unemployed', '%', '0', '5e6'],
            ['activity_rate', '%', '0', '100'],
            ['average_gross_wage', '%', '0', '5e4'],
            ['consumer_confidence', '%', '-100', '50'],
            ['cpi_annual_rate', '%', '0', '500'],
            ['employment_rate', '%', '0', '100'],
            ['gdp_qoq_sa', '%', '0', '500'],
            ['gdp_regional_growth', '%', '0', '500'],
            ['nominal_wage_growth', '%', '0', '500'],
            ['real_wage_growth', '%', '0', '500'],
            ['registered_unemployment_rate', '%', '0', '100'],
            ['retail_sales', '%', '0', '500'],
        ],
        'models': [
            'poc_metrics_population',
            'poc_metrics_gdp_current_prices',
            'poc_metrics_unemployment_rate',
            'poc_metrics_gdp_volume_growth',
            'poc_metrics_industrial_production',
            'poc_metrics_construction_output',
            'poc_metrics_median_wage',
            'poc_metrics_price_m2_secondary',
            'poc_metrics_arope_rate',
            'poc_metrics_long_term_unemployment',
            'poc_metrics_registered_unemployed',
        ],
    }) }}
{% endmacro %}
