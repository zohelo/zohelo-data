{# NBP capital adequacy and senior loan officer survey (#3464, #3465): Poland. Capital ratios in per cent: total
   capital ratio 15.2 (2014Q1) to 22.0 (2023Q3), CET1 13.9 to 20.4 (layout probe 46553206750); the bounds 5-40 catch a
   fraction stored as a per cent or a ratio read from an amount column. The survey's net percentages are fractions
   between -1 and 1 by their definition (share of easing minus share of tightening answers; -0.998 to 0.962 in the
   probe). bank_total_capital_ratio is registered by knf_banking; the bounds here are
   checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/). #}
{% macro poc_value_range__nbp_banking() %}
    {{ return({
        'bounds': [
            ['bank_total_capital_ratio', 'nbp_banking:%', '5', '40'],
            ['bank_cet1_ratio', 'nbp_banking:%', '5', '40'],
            ['credit_standards_housing_loans', 'nbp_banking:%', '-1', '1'],
            ['credit_standards_consumer_loans', 'nbp_banking:%', '-1', '1'],
        ],
    }) }}
{% endmacro %}
