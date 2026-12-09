{# nbp_financial (registers PLG-039, PLG-040): Gold registration, decision D34 (docs/source-registration.md). Blocks
   'financial_accounts' and 'investment_funds' (models/gold_stage/poc_build_nbp_financial.sql). Poland only: the build stage
   writes geography 'PL' itself, so no geography macro. #}
{% macro poc_source__nbp_financial() %}
    {{ return({'block_model': 'poc_build_nbp_financial', 'blocks': [
        ['financial_accounts', 'NBP financial accounts'],
        ['investment_funds', 'NBP investment funds statistics'],
    ]}) }}
{% endmacro %}
