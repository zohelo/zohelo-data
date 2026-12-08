{# NBP financial accounts and investment funds (#3468, #3469): Poland, layout probe 46557689077, Dev trial
   46559835685. Households' financial net worth (S.14, BF.90), million PLN, quarter ends: 511,562 in Q4 2003 (the
   first), 3,301,412 in Q2 2026 (the last); the bounds 1e5-1e7 catch a value in thousands or in billions. Net asset
   value of all investment funds (Tab.2), million PLN, quarter ends: 105,877 in Q2 2010 (the first), 458,808 in Q3
   2026 (the last); bounds 1e4-5e6. The bounds are
   checked by tests/kpi_value_range.sql once the KPI is defined (semantic_models/kpi/). #}
{% macro poc_value_range__nbp_financial() %}
    {{ return({
        'bounds': [
            ['household_net_financial_worth', 'nbp_financial:financial_accounts:mln_pln:q.s.b.bf90_b9f.s14', '1e5', '1e7'],
            ['investment_funds_net_assets', 'nbp_financial:investment_funds:mln_pln:tab2.net_assets_value_total', '1e4', '5e6'],
        ],
    }) }}
{% endmacro %}
