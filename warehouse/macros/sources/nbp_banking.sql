{# nbp_banking (registers PLG-038, PLG-044, PLG-037): Gold registration, decision D34 (docs/source-registration.md).
   Blocks 'capital_adequacy', 'credit_survey' and 'banking_sector' (models/gold_stage/poc_build_nbp_banking.sql). Poland
   only: the build stage writes geography 'PL' itself, so no geography macro. #}
{% macro poc_source__nbp_banking() %}
    {{ return({'block_model': 'poc_build_nbp_banking', 'blocks': [
        ['capital_adequacy', 'NBP capital adequacy of the banking sector (COREP)'],
        ['credit_survey', 'NBP senior loan officer opinion survey'],
        ['banking_sector', 'NBP banking sector financial data'],
    ]}) }}
{% endmacro %}
