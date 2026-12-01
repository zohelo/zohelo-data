{# NBP financial accounts and investment funds (#3468, #3469): Poland, layout probe 46557689077; values in the Dev
   trial (PR body). Households' financial net worth (S.14, BF.90), million PLN, quarter ends from Q4 2003: bounds
   1e5-1e7 catch a value in thousands or in billions. Net asset value of all investment funds (Tab.2), million PLN,
   quarter ends from Q2 2010: bounds 1e4-5e6. The KPIs are draft without a metrics model ('models': []). #}
{% macro poc_value_range__nbp_financial() %}
    {{ return({
        'bounds': [
            ['household_net_financial_worth', 'nbp_financial:financial_accounts:mln_pln:q.s.b.bf90_b9f.s14', '1e5', '1e7'],
            ['investment_funds_net_assets', 'nbp_financial:investment_funds:mln_pln:tab2.net_assets_value_total', '1e4', '5e6'],
        ],
        'models': [],
    }) }}
{% endmacro %}
