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
            'poc_metrics_deaths',
            'poc_metrics_live_births',
            'poc_metrics_net_migration',
            'poc_metrics_population_usual_residence',
            'poc_metrics_unemployment_rate_monthly_sa',
        ],
    }) }}
{% endmacro %}
