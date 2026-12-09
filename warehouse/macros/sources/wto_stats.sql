{# wto_stats (register GL-020): Gold registration, decision D34 (docs/source-registration.md). Block 'batis'
   (models/gold_stage/poc_build_wto_stats.sql). #}
{% macro poc_source__wto_stats() %}
    {{ return({'block_model': 'poc_build_wto_stats', 'blocks': [['batis', 'OECD-WTO BaTIS: trade in services by partner and EBOPS 2010 main item']]}) }}
{% endmacro %}

{# Reporters by ISO 3166-1 alpha-2 as BaTIS publishes them (dim_geography iso2, as eea and oecd), and BaTIS' World
   WL as WB:WLD (as epo_statistics and faostat; #3512, read by the per-block stage warehouse/entity/
   gold_wto_stats_build.sql). Static, so the shared map reads no WTO Silver table. The curated stage keeps Poland as
   reporter only. BaTIS' other groups (EU, GEU EU extra-trade, ROW rest of the world) have no Gold key here and stay
   _X with their code: the EU's composition over 2005-2025 is not stated per year in the file. #}
{% macro poc_geography__wto_stats() %}
wto_stats as (
    select
        'wto_stats' as source_system,
        g.iso2 as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'country' and g.iso2 is not null
    union all
    select
        'wto_stats' as source_system,
        'WL' as source_code,
        'WB:WLD' as geography_key
)
{% endmacro %}
