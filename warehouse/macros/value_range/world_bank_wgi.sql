{# #3609 (P1, KPIs without a bound before; Dev run 48132697129, production Gold of 8 Dec through warehouse/kpi.py,
   values in the KPI's unit, min and max of all its measures): wgi_control_of_corruption -2.09597 (SS) to 2.4853
   (SE), Poland 2025-01-01 = 0.848441; wgi_government_effectiveness -2.48593 (KP) to 2.31022 (SG), Poland 2025-01-01
   = 0.796274; wgi_political_stability -3.0482 (SO) to 1.76267 (GL), Poland 2025-01-01 = 0.693775;
   wgi_regulatory_quality -2.95652 (SO) to 2.26784 (LU), Poland 2025-01-01 = 0.788715; wgi_rule_of_law -2.52411 (SO)
   to 2.09736 (FI), Poland 2025-01-01 = 0.568917; wgi_voice_accountability -2.43947 (AF) to 1.87019 (NO), Poland
   2025-01-01 = 0.818719. #}
{% macro poc_value_range__world_bank_wgi() %}
    {{ return({
        'bounds': [
            ['wgi_control_of_corruption', '%', '-5', '5'],
            ['wgi_government_effectiveness', '%', '-5', '5'],
            ['wgi_political_stability', '%', '-10', '5'],
            ['wgi_regulatory_quality', '%', '-10', '5'],
            ['wgi_rule_of_law', '%', '-10', '5'],
            ['wgi_voice_accountability', '%', '-5', '5'],
        ],
        'models': [],
    }) }}
{% endmacro %}
