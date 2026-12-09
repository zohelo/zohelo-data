{# nbp_markets (register PLG-043): Gold registration, decision D34 (docs/source-registration.md). Block
   'auction_yields' (models/gold_stage/poc_build_nbp_markets.sql). Poland only: the build stage writes geography 'PL'
   itself, so no geography macro. #}
{% macro poc_source__nbp_markets() %}
    {{ return({'block_model': 'poc_build_nbp_markets', 'blocks': [
        ['auction_yields', 'NBP Treasury securities yields at primary auctions'],
    ]}) }}
{% endmacro %}
