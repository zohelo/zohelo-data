{# nbp_payments (registers PLG-041, PLG-045): Gold registration, decision D34 (docs/source-registration.md). Blocks
   'cash' and 'cards' (models/gold_stage/poc_build_nbp_payments.sql). Poland only: the build stage writes geography 'PL'
   itself, so no geography macro. #}
{% macro poc_source__nbp_payments() %}
    {{ return({'block_model': 'poc_build_nbp_payments', 'blocks': [
        ['cash', 'NBP banknotes and coins in circulation'],
        ['cards', 'NBP payment cards, card transactions, ATMs and acquiring'],
    ]}) }}
{% endmacro %}
