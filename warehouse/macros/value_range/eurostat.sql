{# Eurostat (moved from tests/metrics_value_range.sql). population: persons; largest area EEA31 2020 =
   519,826,027 (demo_pjan, #2788). gdp_current_prices: million EUR (CP_MEUR), and million national currency (CP_MNAC),
   largest HU 2025 = 87,307,647 million HUF (nama_10_gdp, #2788). core_inflation: 550.6 (Dev trial 43093114523: a
   candidate country in the 1990s). min_wage: national currencies; 322,800 (Dev trial 43093114523).
   industrial_production: % change on a year earlier. construction_output: % change on a year earlier; 261 (Dev trial
   43093114523). The bounds from core_inflation on came with the slice needs-block rows (#2743).
   #3602 (Dev trial 48024845680, production Gold of 8 Dec): deaths 123 to 5,351,248 (EEA31 2018), Poland 2025 = 405,747;
   live_births 204 to 7,882,354 (EEA31 1964), Poland 2025 = 238,264; net_migration (with the statistical adjustment)
   -3,082,924 to 3,440,705 (EU27_2020 2022), Poland 2025 = 2,753; population_usual_residence 0 to 519,826,027 (EEA31
   2020), Poland 2025 = 36,497,495: the zeros are areas with no residents, every year of them 0 and published so (Dev
   probe 48025304118: not-regionalised NUTS:HUX, HUXX, ALX, ALXX, FRX, FRXX and NO0B Jan Mayen and Svalbard), so the
   lower bound stays inclusive; unemployment_rate_monthly_sa (UNE_RT_M, total) 1.3 to 36.7 (MK 2006-09), Poland
   2026-10 = 3.6. #}
{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): activity_rate 53.3 (TR) to 90.5 (IS), Poland
   2026-04-01 = 82; basic_digital_skills 23.32 (AL) to 83.61 (NL), Poland 2025-01-01 = 50.42; bond_yield_10y -0.65
   (DE) to 29.24 (GR), Poland 2026-10-01 = 6.32; business_climate -66.4 (LU) to 44.4 (MT), Poland 2026-11-01 =
   -14.9; capacity_utilisation 42.6 (CY) to 90.8 (CZ), Poland 2026-10-01 = 78.4; child_arope 10.3 (SI) to 62 (AL),
   Poland 2025-01-01 = 15.6; consumer_confidence -81.3 (GR) to 16.3 (IE), Poland 2026-11-01 = -16.7;
   current_account_components -66,870 (IE) to 82,028 (DE), Poland 2026-04-01 = 10,119.1; current_account_gdp -61.9
   (IE) to 37.6 (NO), Poland 2026-04-01 = -2.7; employment_rate 46.7 (MK) to 88.3 (IS), Poland 2026-04-01 = 79.4;
   esi -10.2 (RO) to 178.2 (PL), Poland 2026-11-01 = 98.3; fdi_inflow -458,502 (EUROSTAT:EU27_2020) to 1,133,750
   (EUROSTAT:EU27_2020), Poland 2025-01-01 = 15,551; gdp_contributions -84.55 (IE) to 69.83 (IE), Poland 2026-07-01
   = -5.99; gdp_per_capita_pps 26 (AL) to 280 (LU), Poland 2024-01-01 = 78; gdp_qoq_sa -19 (RS) to 24.7 (IE), Poland
   2026-07-01 = 0.8; gdp_regional_growth -16 (LV) to 24.6 (IE), Poland 2024-01-01 = 3; gender_pay_gap -1.3 (TR) to
   30.9 (EE), Poland 2024-01-01 = 4; gerd_gdp 0.19 (AL) to 5.13 (KR), Poland 2025-01-01 = 1.5; gfcf_by_asset 49.8
   (BG) to 19,640,429 (HU), Poland 2025-01-01 = 677,617; gfcf_growth -74.9 (IE) to 297.9 (IE), Poland 2026-07-01 =
   8.6; gfcf_rate 4.5 (BG) to 53.2 (IE), Poland 2025-01-01 = 17.3; gg_balance_gdp -32.2 (IE) to 6.9 (FI), Poland
   2025-01-01 = -7.2; gg_debt_gdp 3.9 (EE) to 244.5 (BG), Poland 2025-01-01 = 59.6; ghg_emissions 1.83974 (MT) to
   4,866.91 (EUROSTAT:EU27_2020), Poland 2024-01-01 = 341.034; gini 20.9 (SK) to 46.6 (XK), Poland 2025-01-01 =
   24.9; gva_by_section 602.6 (BG) to 74,825,185 (HU), Poland 2025-01-01 = 3,450,165; job_vacancy_rate 0.1 (GR) to
   6.4 (CZ), Poland 2025-10-01 = 0.7; labour_productivity -20.5 (GB) to 25.9 (ME), Poland 2026-07-01 = 3.9;
   life_expectancy 62.7 (PT) to 85.6 (SM), Poland 2024-01-01 = 78.5; neet_rate 3.9 (NL) to 38.1 (TR), Poland
   2025-01-01 = 9.2; niip_gdp -197.7 (IE) to 105.3 (MT), Poland 2025-01-01 = -29.7; old_age_dependency 6.4 (TR) to
   46.6 (MC), Poland 2025-01-01 = 32.7; ppi_annual_rate -37.4 (NO) to 79.3 (NO), Poland 2026-10-01 = 7.6;
   recycling_rate 0 (BA) to 71.4 (DE), Poland 2024-01-01 = 31.1; reer 34.294 (LT) to 195.562 (BR), Poland 2026-09-01
   = 117.487; retail_sales -81.2 (LU) to 67.4 (RS), Poland 2026-10-01 = 3.3; social_spending_gdp 7.4 (IE) to 27.5
   (FI), Poland 2024-01-01 = 18.3; tertiary_attainment 7 (IT) to 66.8 (IE), Poland 2025-01-01 = 45.2;
   total_fertility_rate 1.01 (MT) to 4.07 (IE), Poland 2024-01-01 = 1.14; unit_labour_cost -22.7 (LV) to 1,659.2
   (BG), Poland 2026-07-01 = 2.6; youth_unemployment 2.7 (JP) to 62.6 (MK), Poland 2026-10-01 = 12.3. #}
{% macro poc_value_range__eurostat() %}
    {{ return({
        'bounds': [
            ['population', '%', '0', '1e9'],
            ['gdp_current_prices', 'eurostat:NAMA_10_GDP:CP_MEUR:B1GQ', '0', '3e7'],
            ['gdp_current_prices', 'eurostat:NAMA_10_GDP:CP_MNAC:B1GQ', '0', '1e9'],
            ['inflation', '%', '-100', '3000'],
            ['unemployment_rate', '%', '0', '60'],
            ['gdp_per_capita', '%', '0', '2e5'],
            ['gdp_volume_growth', '%', '-50', '100'],
            ['core_inflation', '%', '-10', '600'],
            ['min_wage', '%', '1', '1e6'],
            ['adult_learning', '%', '0', '100'],
            ['industrial_production', '%', '-100', '300'],
            ['construction_output', '%', '-100', '400'],
            ['arope_rate', '%', '0', '100'],
            ['long_term_unemployment', '%', '0', '100'],
            ['deaths', '%', '1', '1e7'],
            ['live_births', '%', '1', '2e7'],
            ['net_migration', '%', '-1e7', '1e7'],
            ['population_usual_residence', '%', '0', '1e9'],
            ['unemployment_rate_monthly_sa', '%', '0', '60'],
            ['activity_rate', '%', '0', '100'],
            ['basic_digital_skills', '%', '0', '100'],
            ['bond_yield_10y', '%', '-2', '100'],
            ['business_climate', '%', '-200', '100'],
            ['capacity_utilisation', '%', '0', '100'],
            ['child_arope', '%', '0', '100'],
            ['consumer_confidence', '%', '-200', '50'],
            ['current_account_components', '%', '-2e5', '2e5'],
            ['current_account_gdp', '%', '-200', '100'],
            ['employment_rate', '%', '0', '100'],
            ['esi', '%', '-50', '500'],
            ['fdi_inflow', '%', '-1e6', '5e6'],
            ['gdp_contributions', '%', '-200', '200'],
            ['gdp_per_capita_pps', '%', '0', '1000'],
            ['gdp_qoq_sa', '%', '-50', '50'],
            ['gdp_regional_growth', '%', '-50', '50'],
            ['gender_pay_gap', '%', '-5', '100'],
            ['gerd_gdp', '%', '0', '20'],
            ['gfcf_by_asset', '%', '0', '5e7'],
            ['gfcf_growth', '%', '-200', '1000'],
            ['gfcf_rate', '%', '0', '200'],
            ['gg_balance_gdp', '%', '-100', '20'],
            ['gg_debt_gdp', '%', '0', '500'],
            ['ghg_emissions', '%', '0', '1e4'],
            ['gini', '%', '0', '100'],
            ['gva_by_section', '%', '0', '2e8'],
            ['job_vacancy_rate', '%', '0', '20'],
            ['labour_productivity', '%', '-50', '100'],
            ['life_expectancy', '%', '0', '130'],
            ['neet_rate', '%', '0', '100'],
            ['niip_gdp', '%', '-500', '500'],
            ['old_age_dependency', '%', '0', '100'],
            ['ppi_annual_rate', '%', '-100', '200'],
            ['recycling_rate', '%', '0', '100'],
            ['reer', '%', '0', '500'],
            ['retail_sales', '%', '-200', '200'],
            ['social_spending_gdp', '%', '0', '100'],
            ['tertiary_attainment', '%', '0', '100'],
            ['total_fertility_rate', '%', '0', '10'],
            ['unit_labour_cost', '%', '-50', '5000'],
            ['youth_unemployment', '%', '0', '100'],
        ],
        'models': [
            'poc_metrics_population',
            'poc_metrics_gdp_current_prices',
            'poc_metrics_inflation',
            'poc_metrics_unemployment_rate',
            'poc_metrics_gdp_per_capita',
            'poc_metrics_gdp_volume_growth',
            'poc_metrics_core_inflation',
            'poc_metrics_min_wage',
            'poc_metrics_adult_learning',
            'poc_metrics_industrial_production',
            'poc_metrics_construction_output',
            'poc_metrics_arope_rate',
            'poc_metrics_long_term_unemployment',
        ],
    }) }}
{% endmacro %}
