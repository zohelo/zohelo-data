{# GUS BDL (moved from tests/metrics_value_range.sql). unemployment_rate: percent of the labour force, BDL
   P2361 up to 14.3 (#2788). industrial_production: index, previous year = 100. employment_enterprise: persons; Poland
   6,702,934 in 2026-08. median_wage: PLN; Poland 7,530.45 in 2026-03. price_m2_secondary: PLN per m2; 2,202 the
   lowest (Dev trial 43093114523). The bounds from adult_learning on came with the slice needs-block rows (#2743).
   #3602 (Dev trial 48024845680, production Gold of 8 Dec): live_births (P1873) 83 to 413,300 (Poland 2010), Poland 2025 =
   238,264; dwellings_completed (P3824) 5 to 238,490 (Poland 2022), Poland 2025 = 208,297; population_density (P2425,
   persons per km2) 17.7 to 4,004.8 (TERC:2476, 2010), Poland 2025 = 118.9. #}
{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): activity_rate 51.1 (TERC:28) to 61.5 (TERC:14),
   Poland 2020-01-01 = 56.1; area 13 (TERC:2476) to 313,933 (PL), Poland 2025-01-01 = 313,933; average_gross_wage
   2,106.84 (TERC:3008) to 14,874.2 (TERC:0211), Poland 2025-01-01 = 9,371.11; cpi_annual_rate 98.3 (TERC:26) to
   331.9 (NUTS:PL4), Poland 2026-01-01 = 102.4; disposable_income_pc 907.28 (TERC:18) to 4,033.85 (TERC:14), Poland
   2025-01-01 = 3,500.21; employment_rate 45.2 (TERC:32) to 58.4 (TERC:14), Poland 2020-01-01 = 54.3;
   gdp_regional_growth 95.3 (TERC:18) to 109.4 (TERC:24), Poland 2024-01-01 = 103.2; investment_outlays 1,904,132
   (TERC:20) to 281,818,417 (PL), Poland 2024-01-01 = 263,925,647; life_expectancy 70.1 (TERC:10) to 84.17
   (TERC:18), Poland 2025-01-01 = 75.37; old_age_dependency 16.1 (TERC:08) to 37.6 (TERC:26), Poland 2025-01-01 =
   32.6; pensioners 200,069 (TERC:16) to 9,450,210 (PL), Poland 2025-01-01 = 9,450,210; registered_unemployment_rate
   1 (TERC:2469) to 38.7 (TERC:1430), Poland 2025-01-01 = 5.7; total_fertility_rate 0.981 (TERC:26) to 1.625
   (TERC:22), Poland 2025-01-01 = 1.068; vacancies_per_unemployed 5.16 (TERC:08) to 27.2 (TERC:18), Poland
   2025-01-01 = 15.87; zus_pension_avg 1,472.22 (TERC:18) to 4,851.75 (TERC:24), Poland 2025-01-01 = 4,305.96. #}
{% macro poc_value_range__gus_bdl() %}
    {{ return({
        'bounds': [
            ['population', '%', '0', '5e7'],
            ['unemployment_rate', '%', '0', '60'],
            ['adult_learning', '%', '0', '100'],
            ['extreme_poverty', '%', '0', '100'],
            ['industrial_production', '%', '1', '300'],
            ['employment_enterprise', '%', '1000', '2e7'],
            ['median_wage', '%', '500', '1e5'],
            ['price_m2_secondary', '%', '300', '1e5'],
            ['registered_unemployed', '%', '0', '5e6'],
            ['live_births', '%', '1', '1e6'],
            ['dwellings_completed', '%', '1', '1e6'],
            ['population_density', '%', '1', '1e5'],
            ['activity_rate', '%', '0', '100'],
            ['area', '%', '0', '1e6'],
            ['average_gross_wage', '%', '0', '5e4'],
            ['cpi_annual_rate', '%', '0', '1000'],
            ['disposable_income_pc', '%', '0', '1e4'],
            ['employment_rate', '%', '0', '100'],
            ['gdp_regional_growth', '%', '0', '500'],
            ['investment_outlays', '%', '0', '1e9'],
            ['life_expectancy', '%', '0', '130'],
            ['old_age_dependency', '%', '0', '100'],
            ['pensioners', '%', '0', '2e7'],
            ['registered_unemployment_rate', '%', '0', '100'],
            ['total_fertility_rate', '%', '0', '5'],
            ['vacancies_per_unemployed', '%', '0', '100'],
            ['zus_pension_avg', '%', '0', '1e4'],
        ],
        'models': [
            'poc_metrics_population',
            'poc_metrics_unemployment_rate',
            'poc_metrics_adult_learning',
            'poc_metrics_extreme_poverty',
            'poc_metrics_industrial_production',
            'poc_metrics_employment_enterprise',
            'poc_metrics_median_wage',
            'poc_metrics_price_m2_secondary',
            'poc_metrics_registered_unemployed',
        ],
    }) }}
{% endmacro %}
