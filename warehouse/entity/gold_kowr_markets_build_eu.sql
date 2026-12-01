-- Gold build stage of the KOWR weekly grain report (register PLS-033), table "Ceny zakupu zbóż w krajach UE", by rule
-- (docs/gold-coverage.md; rule in docs/sources/kowr_markets.md "Gold by rule"): every published weekly purchase price
-- of silver.kowr_markets_eu_prices in the common observation shape (the 21 columns of poc_build_nbp.sql, same order).
-- Applied by warehouse/observations.py to the table's files as one block. Relations:
--   silver      the data files of silver.kowr_markets_eu_prices (commodity x member state x week)
--   geo_map     gold.map_geography rows of kowr_markets (static rows of macros/sources/kowr_markets.sql, never Silver:
--               the 27 member states by their Polish names as printed, "Średnio w UE" = EUROSTAT:EU27_2020)
--   block_id    = kowr_markets_eu_prices (the Silver table)
--   measure_key = kowr_markets:kowr_markets_eu_prices:EUR_T:<commodity_code>@W: one measure per commodity (wheat,
--                 barley, maize); each member state and the EU average is a series of it; one frequency (W)
--   unit        = EUR_T (EUR per tonne) as published (D33); the PLN price and the changes are KOWR's derivations
--                 and are not in Silver
--   geography   = the member state as printed; the EU average "Średnio w UE" is the area EU27_2020 (the table's 27
--                 member states). A name the map does not hold stays _X with the name
--   date_key    = the Monday of the week the table names (frequency W), period_label the ISO week YYYY-Www
--   breakdown   = '{}' and is_total for every row
--   status      = ok
-- Not loaded:
--   a cell without a price (value null: "-" brak danych, "0" printed for a member state without a report, or a cell
--   whose PLN price disagrees with its EUR price, value_flag pln_mismatch); never 0
--   a period that is not one week (Monday to Sunday): the two-week period 18-31.12.2023 (a two-week average is no
--   ISO week and is never folded into one; 84 rows, 31 prices in Dev trial 46633785979)
select
    'kowr_markets' as source_system,
    'kowr_markets_eu_prices' as block_id,
    'KOWR grain purchase prices in the EU member states: every published weekly price' as block_name,
    'kowr_markets:kowr_markets_eu_prices:' || s.unit_code || ':' || s.commodity_code || '@W' as measure_key,
    'Purchase price, ' || case s.commodity_code
        when 'wheat' then 'wheat'
        when 'barley' then 'barley'
        when 'maize' then 'maize'
    end || ', by EU member state, weekly (KOWR from European Commission data)' as measure_name,
    s.commodity_code as measure_codes,
    s.unit_code,
    'EUR/t' as unit_name,
    s.country_name as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'W' as frequency,
    s.period_start as date_key,
    strftime(s.period_start, '%G-W%V') as period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    cast(s.value as double) as value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
left join geo_map as g on s.country_name = g.source_code
where
    s.value is not null
    and s.period_end = s.period_start + 6
    and dayofweek(s.period_start) = 1
