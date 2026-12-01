-- Gold build stage of the KOWR weekly grain report (register PLS-033), table "Eksportowe ceny zbóż na rynkach
-- zagranicznych (na bazie FOB)", by rule (docs/gold-coverage.md; rule in docs/sources/kowr_markets.md "Gold by
-- rule"): every published price of silver.kowr_markets_fob_prices in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations:
--   silver      the data files of silver.kowr_markets_fob_prices (commodity x export market x quotation date)
--   geo_map     gold.map_geography rows of kowr_markets (static rows of macros/sources/kowr_markets.sql, never Silver)
--   block_id    = kowr_markets_fob_prices (the Silver table)
--   measure_key = kowr_markets:kowr_markets_fob_prices:EUR_T:<commodity_code>.<market_code>@D: one measure per
--                 commodity x export market, as the curated stage; one frequency (D, the quotation date the table
--                 names, one quotation a week)
--   unit        = EUR_T (EUR per tonne) as published (D33)
--   geography   = the port's area: US (Gulf), FR (Rouen, Bordeaux); BLACK_SEA stays _X with its code
--   breakdown   = '{}' and is_total for every row
--   status      = ok
-- Not loaded: a cell without a price (value null: "-" brak danych, a lone "0", or a row whose zł/t price disagrees
-- with its EUR price, value_flag zl_t_mismatch); never 0. The curated poc_build_kowr_markets (block
-- fob_export_prices, its own keys) stays the KPI layer; each of its rows is a row here.
select
    'kowr_markets' as source_system,
    'kowr_markets_fob_prices' as block_id,
    'KOWR grain export prices FOB: every published price' as block_name,
    'kowr_markets:kowr_markets_fob_prices:' || s.unit_code || ':' || s.commodity_code || '.' || s.market_code || '@D'
        as measure_key,
    'Export price FOB, ' || case s.commodity_code
        when 'wheat' then 'milling wheat'
        when 'feed_barley' then 'feed barley'
        when 'maize' then 'maize'
    end || ', ' || case s.market_code
        when 'hrw_us_gulf' then 'HRW, US Gulf'
        when 'srw_us_gulf' then 'SRW, US Gulf'
        when 'us_gulf' then 'US Gulf'
        when 'rouen' then 'Rouen'
        when 'bordeaux' then 'Bordeaux'
        when 'black_sea' then 'Black Sea ports'
    end || ' (KOWR from EC data)' as measure_name,
    s.commodity_code || '.' || s.market_code as measure_codes,
    s.unit_code,
    'EUR/t' as unit_name,
    s.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'D' as frequency,
    s.quote_date as date_key,
    strftime(s.quote_date, '%Y-%m-%d') as period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    cast(s.value as double) as value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
left join geo_map as g on s.area_code = g.source_code
where s.value is not null
