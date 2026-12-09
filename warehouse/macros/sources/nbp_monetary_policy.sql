{# nbp_monetary_policy (register PLG-042): Gold registration, decision D34 (docs/source-registration.md). Block
   'monetary_policy_rates' (models/gold_stage/poc_build_nbp_monetary_policy.sql). Poland only: the build stage writes
   geography 'PL' itself, so no geography macro. #}
{% macro poc_source__nbp_monetary_policy() %}
    {{ return({'block_model': 'poc_build_nbp_monetary_policy', 'blocks': [
        ['monetary_policy_rates', 'NBP central bank interest rates (monthly)'],
    ]}) }}
{% endmacro %}
