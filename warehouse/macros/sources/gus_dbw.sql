{# GUS DBW geography codes (D34 registration, docs/source-registration.md): territory names of the
   cross-section positions, generated from dim_geography, and seed dbw_area by position id (D46). #}
{% macro poc_geography__gus_dbw() %}
-- DBW cross-section positions are territory names without codes (warehouse/entity/gold_gus_dbw_areas.sql). The
-- map lists the names DBW gives Polish areas, generated from the areas themselves (geo, current TERC), and reads
-- no DBW table (D46): POLSKA, the voivodeships (also as "REGION <NAME>"), the NUTS macroregions and regions, the
-- subregions, and the powiaty ("POWIAT <NAME>"; a city with powiat rights "POWIAT M. <NAME>", the capital also
-- "POWIAT M. ST. WARSZAWA"). A name is kept only where it is one unit: where the most specific rule (rank) gives
-- one name two areas (ten pairs of land powiaty share a name), it maps to '_X'. Such a unit is mapped by its
-- DBW position id instead, in seed dbw_area (source code "<NAME> #<position id>", the areas step tries it first;
-- evidence per row). DBW names of gminas, towns, districts and countries are not generated: they stay '_X' with
-- the code kept.
gus_dbw_named as (
    select
        1 as name_rank,
        'POLSKA' as source_code,
        'PL' as geography_key
    union all
    select
        1 as name_rank,
        'MAKROREGION WOJEWÓDZTWO MAZOWIECKIE' as source_code,
        'TERC:14' as geography_key
    union all
    select
        2 as name_rank,
        v.prefix || upper(g.name_pl) as source_code,
        g.geography_key
    from geo as g
    cross join (values (''), ('REGION ')) as v (prefix)
    where g.level_name = 'wojewodztwo'
    union all
    select
        3 as name_rank,
        v.prefix || regexp_replace(upper(g.name_pl), '^(MAKROREGION|REGION) ', '') as source_code,
        g.geography_key
    from geo as g
    cross join (values ('MAKROREGION '), ('REGION ')) as v (prefix)
    where g.level_name in ('makroregion', 'region')
    union all
    select
        4 as name_rank,
        'PODREGION ' || v.prefix
        || regexp_replace(regexp_replace(upper(g.name_pl), '^PODREGION ', ''), '^(M\. ST\. |M\. |MIASTO )', '')
            as source_code,
        g.geography_key
    from geo as g
    cross join (values (''), ('M. '), ('MIASTO '), ('M. ST. ')) as v (prefix)
    where g.level_name = 'podregion'
    union all
    select
        5 as name_rank,
        case when substr(g.terc_code, 3, 2) >= '61' then 'POWIAT M. ' else 'POWIAT ' end || upper(g.name_pl)
            as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'powiat'
    union all
    select
        5 as name_rank,
        'POWIAT M. ST. ' || upper(g.name_pl) as source_code,
        g.geography_key
    from geo as g
    where g.level_name = 'powiat' and g.terc_code = '1465'
    union all
    select
        0 as name_rank,
        upper(trim(a.name)) || ' #' || cast(a.position_id as varchar) as source_code,
        a.geography_key
    from {{ ref('dbw_area') }} as a
),

gus_dbw as (
    select
        'gus_dbw' as source_system,
        source_code,
        case when count(distinct geography_key) = 1 then min(geography_key) else '_X' end as geography_key
    from gus_dbw_named
    group by source_code, name_rank
    qualify name_rank = min(name_rank) over (partition by source_code)
)
{% endmacro %}

{# DBW blocks: indicator × section × presentation × periodicity; the files (one per year) share the prefix. #}
{% macro poc_dbw_blocks() %}
    select * from (
        values
        ('581_57_93_4', 'Ludność — makroregiony, regiony, podregiony; charakter miejscowości; płeć; grupy wieku', 'A'),
        ('581_16_2_1', 'Ludność — Polska, dane miesięczne', 'M'),
        -- zohelo-bi first slice, every source per KPI (O31, #2592); file stem without year
        ('305_739_5_1', 'Wskaźniki cen towarów i usług konsumpcyjnych — analogiczny okres = 100, do 2025', 'M'),
        ('305_1722_5_1', 'Wskaźniki cen towarów i usług konsumpcyjnych — analogiczny okres = 100, od 2026', 'M'),
        ('305_1721_5_3', 'Wskaźniki cen towarów i usług konsumpcyjnych — województwa, kwartalne, od 2026', 'Q'),
        ('376_2_243_1', 'Przeciętne miesięczne wynagrodzenie brutto w sektorze przedsiębiorstw [zł]', 'M'),
        ('376_2_184_1', 'Wynagrodzenie w sektorze przedsiębiorstw — analogiczny okres = 100, nominalnie', 'M'),
        ('376_16_182_1', 'Wynagrodzenie w sektorze przedsiębiorstw — analogiczny okres = 100, realnie', 'M'),
        ('398_16_243_3', 'Przeciętne miesięczne wynagrodzenie brutto w gospodarce narodowej [zł]', 'Q'),
        ('398_16_184_3', 'Wynagrodzenie w gospodarce narodowej — analogiczny okres = 100, nominalnie', 'Q'),
        ('398_16_182_3', 'Wynagrodzenie w gospodarce narodowej — analogiczny okres = 100, realnie', 'Q'),
        ('875_143_95_1', 'Stopa bezrobocia rejestrowanego — Polska, województwa, powiaty', 'M'),
        ('1514_1360_95_3', 'Stopa bezrobocia - BAEL — Polska, makroregiony, województwa, regiony', 'Q'),
        ('1513_1360_95_3', 'Wskaźnik zatrudnienia - BAEL — Polska, makroregiony, województwa, regiony', 'Q'),
        ('1512_1360_95_3', 'Współczynnik aktywności zawodowej - BAEL — Polska, makroregiony, województwa, regiony', 'Q'),
        ('1038_16_389_3', 'PKB — analogiczny okres = 100, ceny stałe 2020', 'Q'),
        ('1038_16_390_3', 'PKB — okres poprzedni = 100, wyrównany sezonowo, ceny stałe 2020', 'Q'),
        ('1038_16_92_4', 'PKB — rok poprzedni = 100, ceny stałe', 'A'),
        ('1038_16_105_4', 'PKB — ceny bieżące [mln zł]', 'A'),
        ('1173_793_92_4', 'PKB w ujęciu regionalnym — rok poprzedni = 100, ceny stałe', 'A'),
        ('814_2_7_1', 'Produkcja sprzedana przemysłu — analogiczny okres = 100, ceny stałe', 'M'),
        ('392_16_223_1', 'Produkcja budowlano-montażowa — analogiczny okres = 100, wyrównana sezonowo', 'M'),
        ('109_849_7_1', 'Sprzedaż detaliczna towarów — analogiczny okres = 100, ceny stałe', 'M'),
        ('469_16_117_1', 'Bieżący wskaźnik ufności konsumenckiej (BWUK)', 'M'),
        -- slice needs-block rows (O36, #2743)
        ('1603_1339_116_4', 'Odsetek osób zagrożonych ubóstwem lub wykluczeniem społecznym — makroregiony, regiony', 'A'),
        ('1618_1335_95_4', 'Stopa bezrobocia długotrwałego - BAEL', 'A'),
        ('1714_1575_243_1', 'Mediana wynagrodzeń miesięcznych brutto (Rozkład wynagrodzeń) [zł]', 'M'),
        ('309_485_180_3', 'Średnie ceny za 1 m2 lokali mieszkalnych sprzedanych w ramach transakcji rynkowych [zł]', 'Q'),
        ('507_870_93_1', 'Bezrobotni zarejestrowani — płeć, wiek', 'M')
    ) as t (block_id, block_name, freq_code)
{% endmacro %}

{# DBW block rules. regional: only Poland and voivodeships are read (poc_src_dbw.py REGIONAL, territory in
   position 1). total_labels ('|'-separated, lower case): positions that count as the total where the block has
   no "ogółem" (the age band and duration of the LFS long-term rate, the residence basis of the median wage).
   measure_dimension: a dimension whose position names the measure (the market of the dwelling prices). #}
{% macro poc_dbw_block_rules() %}
    select * from (
        values
        ('1618_1335_95_4', false, 'od 15 do 74 lat|12 miesięcy i więcej', ''),
        ('1714_1575_243_1', true, 'miejsce zamieszkania', ''),
        ('309_485_180_3', true, '', 'rodzaj rynku nieruchomości'),
        ('507_870_93_1', true, '', '')
    ) as t (block_id, regional, total_labels, measure_dimension)
{% endmacro %}

{# Gold block (D34; moved here from the shared lists of macros/poc_blocks.sql on 27 November). #}
{% macro poc_source__gus_dbw() %}
    {{ return({
        'block_model': 'poc_build_dbw',
        'activated': "select 'gus_dbw', block_id, block_name from (" ~ poc_dbw_blocks() ~ ")",
    }) }}
{% endmacro %}
