{# cez_ari (register PLS-039; #3479): geography codes (D34 registration, docs/source-registration.md). The source has
   no curated Gold block: its weekly rows go to Gold by rule through gold.observations
   (warehouse/entity/gold_cez_ari_build.sql, D35 (4)), which reads this map as lookup geo_map. Geography from geo only
   (the map never waits for the source's Silver table): the 4-digit TERYT powiat code (Silver pads the file's 3-digit
   codes) -> its powiat; a code no longer in TERYT stays unmatched (_X). #}
{% macro poc_geography__cez_ari() %}
cez_ari as (
    select
        'cez_ari' as source_system,
        left(g.terc_code, 4) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'powiat'
)
{% endmacro %}
