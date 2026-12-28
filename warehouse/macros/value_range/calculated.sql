{# Possible range of the KPIs that we calculate ourselves, in percent; no source gives it.
   real_interest_rate: the reference rate less the change of consumer prices, in percent.
   real_wage_growth: the yearly change of wages after the change of consumer prices, in percent.
   The formulas stand in warehouse/kpi_rules/calculated.yaml. #}
{% macro poc_value_range__calculated() %}
    {{ return({
        'bounds': [
            ['real_interest_rate', '%', '-30', '30'],
            ['real_wage_growth', '%', '-50', '100'],
        ],
    }) }}
{% endmacro %}
