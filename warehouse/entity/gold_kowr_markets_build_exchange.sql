-- Gold build stage of the KOWR weekly grain report (register PLS-033), table "Ceny wybranych zbóż na krajowych
-- giełdach towarowych", by rule (docs/gold-coverage.md; rule in docs/sources/kowr_markets.md "Gold by rule"): every
-- published weekly offer price of silver.kowr_markets_exchange_offers in the common observation shape (the 21 columns
-- of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.
-- Relations:
--   silver      the data files of silver.kowr_markets_exchange_offers (commodity x week; minimum, maximum, average)
--   block_id    = kowr_markets_exchange_offers (the Silver table)
--   measure_key = kowr_markets:kowr_markets_exchange_offers:PLN_T:<commodity>.<min|max|avg>@W: one measure per
--                 commodity x statistic as published (sale offers, not transaction prices); one frequency (W). The
--                 five commodities of the Bronze guard are named below; a name outside them gives a null key, and
--                 the builder rejects the block whole (never a guessed code)
--   unit        = PLN_T (zł per tonne) as published (D33); the changes in % are derivations and not in Silver
--   geography   = Poland (PL, static row of macros/sources/kowr_markets.sql): offers on the Polish exchanges
--   date_key    = the Monday of the week the table names (frequency W), period_label the ISO week YYYY-Www
--   breakdown   = '{}' and is_total for every row
--   status      = ok
-- Not loaded: a price that is null ("-" brak danych, or all three of a row whose average lies outside its minimum
-- and maximum, value_flag avg_outside_range); never 0. A period that is not one week (Monday to Sunday) is not
-- loaded and never folded into a week (one two-week period: 5 rows, 15 prices; Dev trial 46633785979).
with prices as (
    select
        s.*,
        p.stat,
        p.price
    from silver as s
    cross join lateral (
        values ('min', s.price_min), ('max', s.price_max), ('avg', s.price_avg)
    ) as p (stat, price)
    where s.period_end = s.period_start + 6 and dayofweek(s.period_start) = 1
),

coded as (
    select
        p.*,
        case p.commodity_name
            when 'pszenica konsumpcyjna' then 'milling_wheat'
            when 'pszenica paszowa' then 'feed_wheat'
            when 'żyto konsumpcyjne' then 'milling_rye'
            when 'jęczmień paszowy' then 'feed_barley'
            when 'kukurydza' then 'maize'
        end as commodity_code
    from prices as p
    where p.price is not null
)

select
    'kowr_markets' as source_system,
    'kowr_markets_exchange_offers' as block_id,
    'KOWR grain sale offers on Polish commodity exchanges: every published weekly price' as block_name,
    'kowr_markets:kowr_markets_exchange_offers:' || c.unit_code || ':' || c.commodity_code || '.' || c.stat || '@W'
        as measure_key,
    'Sale offers on Polish commodity exchanges, ' || replace(c.commodity_code, '_', ' ') || ', '
    || case c.stat when 'min' then 'minimum' when 'max' then 'maximum' else 'average' end
    || ' price, weekly (KOWR)' as measure_name,
    c.commodity_code || '.' || c.stat as measure_codes,
    c.unit_code,
    'zł/t' as unit_name,
    'PL' as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'W' as frequency,
    c.period_start as date_key,
    strftime(c.period_start, '%G-W%V') as period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    cast(c.price as double) as value,
    'ok' as observation_status_key,
    c.source_version,
    c.raw_sha256
from coded as c
left join geo_map as g on g.source_code = 'PL'
