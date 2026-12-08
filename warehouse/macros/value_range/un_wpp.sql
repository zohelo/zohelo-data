{# UN WPP: thousand persons as published (D33); largest area World, WPP 2024 medium-variant peak about 10.3 million
   thousand in the 2080s (10,180,160.751 in 2100; Dev trial 43098260601). Moved from tests/metrics_value_range.sql. #}
{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): life_expectancy 46.3944 (WB:WLD) to 83.7157 (IT),
   Poland 2023-01-01 = 78.6329; old_age_dependency 7.98828 (PL) to 38.346 (FI), Poland 2023-01-01 = 29.9361;
   total_fertility_rate 1.0976 (MT) to 5.3081 (WB:WLD), Poland 2023-01-01 = 1.2994. #}
{% macro poc_value_range__un_wpp() %}
    {{ return({
        'bounds': [
            ['population_projection', '%', '0', '2e7'],
            ['life_expectancy', '%', '0', '130'],
            ['old_age_dependency', '%', '0', '100'],
            ['total_fertility_rate', '%', '0', '20'],
        ],
        'models': [
            'poc_metrics_population_projection',
        ],
    }) }}
{% endmacro %}
