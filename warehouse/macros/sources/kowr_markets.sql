{# kowr_markets (register PLS-033): Gold registration, decision D34 (docs/source-registration.md). Block
   'fob_export_prices' (models/gold_stage/poc_build_kowr_markets.sql). Areas of the export ports: 'US' and 'FR' as ISO codes;
   'BLACK_SEA' has no area and stays unmatched ('_X'). The by-rule stages (warehouse/entity/gold_kowr_markets_build*.sql,
   gold.observations) also use 'PL' (the Polish commodity exchanges) and the member-state names of the EU table as
   printed (the Bronze guard's list, ingestion/to_bronze/kowr_markets): each name to its country by ISO code, the EU
   average 'Średnio w UE' to EUROSTAT:EU27_2020 (the 27 member states the table prints). Static: the map never waits
   for this source. #}
{% macro poc_source__kowr_markets() %}
    {{ return({'block_model': 'poc_build_kowr_markets', 'blocks': [['fob_export_prices', 'KOWR grain export prices FOB (wheat, barley, maize)']]}) }}
{% endmacro %}

{% macro poc_geography__kowr_markets() %}
kowr_markets_eu_names as (
    select * from (
        values
        ('Austria', 'AT'), ('Belgia', 'BE'), ('Bułgaria', 'BG'), ('Chorwacja', 'HR'), ('Cypr', 'CY'),
        ('Czechy', 'CZ'), ('Dania', 'DK'), ('Estonia', 'EE'), ('Finlandia', 'FI'), ('Francja', 'FR'),
        ('Grecja', 'GR'), ('Hiszpania', 'ES'), ('Holandia', 'NL'), ('Irlandia', 'IE'), ('Litwa', 'LT'),
        ('Luksemburg', 'LU'), ('Łotwa', 'LV'), ('Malta', 'MT'), ('Niemcy', 'DE'), ('Polska', 'PL'),
        ('Portugalia', 'PT'), ('Rumunia', 'RO'), ('Słowacja', 'SK'), ('Słowenia', 'SI'), ('Szwecja', 'SE'),
        ('Węgry', 'HU'), ('Włochy', 'IT')
    ) as t (country_name, iso2)
),

kowr_markets as (
    select
        'kowr_markets' as source_system,
        g.iso2 as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'country' and g.iso2 in ('US', 'FR', 'PL')
    union all
    select
        'kowr_markets' as source_system,
        n.country_name as source_code,
        g.geography_key
    from kowr_markets_eu_names as n
    inner join geo as g on n.iso2 = g.iso2 and g.level_name = 'country'
    union all
    select
        'kowr_markets' as source_system,
        'Średnio w UE' as source_code,
        g.geography_key
    from geo as g
    where g.geography_key = 'EUROSTAT:EU27_2020'
)
{% endmacro %}
