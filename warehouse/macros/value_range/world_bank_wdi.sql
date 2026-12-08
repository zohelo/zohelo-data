{# World Bank WDI (moved from tests/metrics_value_range.sql). population: persons; largest area WLD 2025 =
   8,215,424,893 (API SP.POP.TOTL, #2788). gdp_current_prices: million US$ since D33 (metrics convert the published US$
   by scale), the former bound 3e14 US$ / 1e6; and current local currency units, largest IR 2025 = 2.693e17 IRR as
   published (NY.GDP.MKTP.CN, #2788). #3602 (Dev trial 48024845680, production Gold of 8 Dec): employment_rate_15plus
   (SL.EMP.TOTL.SP.ZS, per cent) 19.841 to 87.461 (QA 2022), Poland 2025 = 56.577; net_migration (SM.POP.NETM, persons)
   -10,308,971 to 10,261,166 (WB:HIC 2022), Poland 2025 = -330,820. #}
{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): activity_rate 23.125 (ST) to 90.92 (BI), Poland
   2025-01-01 = 75.019; area 2 (MC) to 129,961,173 (WB:WLD), Poland 2024-01-01 = 306,070; cpi_annual_rate -17.6404
   (GQ) to 23,773.1 (CD), Poland 2025-01-01 = 3.8142; current_account_gdp -147.997 (GQ) to 311.746 (TL), Poland
   2025-01-01 = -0.953363; employment_rate 19.841 (ST) to 87.461 (QA), Poland 2025-01-01 = 56.577; fdi_inflow
   -343,516 (NL) to 3,114,599 (WB:WLD), Poland 2025-01-01 = 20,940; gdp_per_capita_pps 254.388 (LR) to 180,939 (QA),
   Poland 2025-01-01 = 54,262.4; gerd_gdp 0.00544 (ZM) to 6.34589 (IL), Poland 2023-01-01 = 1.55525; gfcf_rate
   -2.42436 (SL) to 93.5475 (MR), Poland 2025-01-01 = 17.0286; gg_balance_gdp -203.719 (KW) to 238.549 (TL), Poland
   2024-01-01 = -6.86114; ghg_emissions 0.0006 (NR) to 53,206.4 (WB:WLD), Poland 2024-01-01 = 348.195; gini 20.2
   (SK) to 71.1 (NA), Poland 2023-01-01 = 28.5; life_expectancy 10.989 (SS) to 86.497 (MC), Poland 2024-01-01 =
   78.4098; neet_rate 2.97 (JP) to 68.658 (NE), Poland 2025-01-01 = 10.088; old_age_dependency 1.01172 (QA) to
   74.7919 (MC), Poland 2025-01-01 = 32.0345; reer 20.3273 (NI) to 3,053.28 (GH), Poland 2025-01-01 = 117.377;
   tertiary_attainment 0 (BF) to 59.2609 (RU), Poland 2021-01-01 = 27.7237; total_fertility_rate 0.582 (MO) to 8.864
   (YE), Poland 2024-01-01 = 1.14; youth_unemployment 0.295 (QA) to 81.882 (DJ), Poland 2025-01-01 = 10.699. #}
{% macro poc_value_range__world_bank_wdi() %}
    {{ return({
        'bounds': [
            ['population', '%', '0', '1e10'],
            ['gdp_current_prices', 'world_bank_wdi:NY.GDP.MKTP.CD', '0', '3e8'],
            ['gdp_current_prices', 'world_bank_wdi:NY.GDP.MKTP.CN', '0', '3e18'],
            ['inflation', '%', '-100', '100000'],
            ['unemployment_rate', '%', '0', '60'],
            ['gdp_per_capita', '%', '0', '5e5'],
            ['gdp_volume_growth', '%', '-100', '200'],
            ['employment_rate_15plus', '%', '0', '100'],
            ['net_migration', '%', '-5e7', '5e7'],
            ['activity_rate', '%', '0', '100'],
            ['area', '%', '0', '5e8'],
            ['cpi_annual_rate', '%', '-50', '5e4'],
            ['current_account_gdp', '%', '-500', '1000'],
            ['employment_rate', '%', '0', '100'],
            ['fdi_inflow', '%', '-1e6', '1e7'],
            ['gdp_per_capita_pps', '%', '0', '5e5'],
            ['gerd_gdp', '%', '0', '20'],
            ['gfcf_rate', '%', '-5', '200'],
            ['gg_balance_gdp', '%', '-500', '500'],
            ['ghg_emissions', '%', '0', '2e5'],
            ['gini', '%', '0', '100'],
            ['life_expectancy', '%', '0', '130'],
            ['neet_rate', '%', '0', '100'],
            ['old_age_dependency', '%', '0', '200'],
            ['reer', '%', '0', '1e4'],
            ['tertiary_attainment', '%', '0', '100'],
            ['total_fertility_rate', '%', '0', '20'],
            ['youth_unemployment', '%', '0', '100'],
        ],
        'models': [
            'poc_metrics_population',
            'poc_metrics_gdp_current_prices',
            'poc_metrics_inflation',
            'poc_metrics_unemployment_rate',
            'poc_metrics_gdp_per_capita',
            'poc_metrics_gdp_volume_growth',
        ],
    }) }}
{% endmacro %}
