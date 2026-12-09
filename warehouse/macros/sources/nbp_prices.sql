{# nbp_prices (registers PLG-035, PLG-036): Gold registration, decision D34 (docs/source-registration.md). Blocks
   'core_inflation' and 'inflation_expectations' (models/gold_stage/poc_build_nbp_prices.sql). Poland only: the build stage
   writes geography 'PL' itself, so no geography macro. #}
{% macro poc_source__nbp_prices() %}
    {{ return({'block_model': 'poc_build_nbp_prices', 'blocks': [
        ['core_inflation', 'NBP core inflation indices'],
        ['inflation_expectations', 'NBP inflation expectations of enterprises'],
    ]}) }}
{% endmacro %}
