{# nbp_reserves (registers PLG-046, PLG-047): Gold registration, decision D34 (docs/source-registration.md). Blocks
   'reserve_assets' and 'reserves_liquidity' (models/gold_stage/poc_build_nbp_reserves.sql). Poland only: the build stage
   writes geography 'PL' itself, so no geography macro. #}
{% macro poc_source__nbp_reserves() %}
    {{ return({'block_model': 'poc_build_nbp_reserves', 'blocks': [
        ['reserve_assets', 'NBP official reserve assets'],
        ['reserves_liquidity', 'NBP international reserves and foreign currency liquidity'],
    ]}) }}
{% endmacro %}
