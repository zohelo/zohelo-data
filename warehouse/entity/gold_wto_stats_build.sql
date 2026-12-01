-- Gold build stage of WTO Stats, OECD-WTO BaTIS BPM6 (register GL-020), by rule (docs/gold-coverage.md; rule in
-- docs/sources/wto_stats.md "Gold by rule"): every published value of silver.wto_stats_services_trade, every
-- reporter, partner, flow, EBOPS 2010 item and year Bronze keeps (Poland as reporter or partner, the group
-- reporters), each of the three published values, in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations:
--   silver      the data files of silver.wto_stats_services_trade (one cell: reporter x partner x flow x item x year,
--               with reported_value, final_value and its methodology code, balanced_value)
--   geo_map     gold.map_geography rows of wto_stats (static ISO2 rows and World of macros/sources/wto_stats.sql,
--               never Silver)
--   block_id    = wto_stats_services_trade (the Silver table)
--   measure_key = wto_stats:wto_stats_services_trade:USD_MN:<flow>.<item>.<value kind>@A: flow X (exports) or M
--                 (imports), item BaTIS' EBOPS 2010 code as published (S total services, SA ... SL, their sub-items,
--                 the derived items SOX, SOX1, SPX1, SPX4), value kind reported (the reporter's own figure), final
--                 (the reporter's series after the OECD-WTO estimation) or balanced (the balanced matrix). The three
--                 kinds are different figures, never combined; every key has one frequency (A)
--   geography   = the reporter, by ISO2 through the source's static rows of the map; WL (World) is WB:WLD. BaTIS'
--                 other groups (EU, GEU EU extra-trade, ROW rest of the world) and codes without a Gold country stay
--                 _X with their code
--   breakdown   = {"partner": <BaTIS partner code>}, the partner name as label; the partner WL (World) is the total
--   value       = as published (D33: millions of US dollars, never rescaled); a published 0 is a 0 (E0 "estimated
--                 as negligible/zero" is a published final value)
--   date_key    = 1 January of the year (frequency A), period_label YYYY
--   status      = reported values ok; final values R_* (reported) ok, A (aggregated from figures of different
--                 methodology) flagged, every other code (E*, M*, W0: estimated or modelled) estimated; every
--                 balanced value estimated (the curated stage's rule)
-- Not loaded: a value the file does not hold (null in Silver: reported_value is empty where the reporter published
-- none; nothing is 0-filled) and a year after the release year (a projection, not an observation; none so far). The
-- curated poc_build_wto_stats (block batis, its own keys) stays the KPI layer; each of its rows is a row here.
with cells as (
    select
        s.*,
        k.value_kind,
        case k.value_kind
            when 'reported' then s.reported_value
            when 'final' then s.final_value
            else s.balanced_value
        end as value
    from silver as s
    cross join (values ('reported'), ('final'), ('balanced')) as k (value_kind)
    where s.year <= cast(regexp_extract(s.release, '([0-9]{4})$', 1) as integer)
)

select
    'wto_stats' as source_system,
    'wto_stats_services_trade' as block_id,
    'OECD-WTO BaTIS BPM6: every published value of trade in services by reporter, partner and EBOPS 2010 item'
        as block_name,
    'wto_stats:wto_stats_services_trade:USD_MN:' || c.flow || '.' || c.item_code || '.' || c.value_kind || '@A'
        as measure_key,
    case c.flow when 'X' then 'Services exports, ' else 'Services imports, ' end
    || c.item_name || ', ' || c.value_kind || ' value (OECD-WTO BaTIS BPM6)' as measure_name,
    c.flow || '.' || c.item_code || '.' || c.value_kind as measure_codes,
    'USD_MN' as unit_code,
    'millions of US dollars' as unit_name,
    c.reporter_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(c.year, 1, 1) as date_key,
    cast(c.year as varchar) as period_label,
    cast(json_object('partner', c.partner_code) as varchar) as breakdown_json,
    cast(json_object('partner', c.partner_name) as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    c.partner_code = 'WL' as is_total,
    c.value,
    case
        when c.value_kind = 'reported' then 'ok'
        when c.value_kind = 'balanced' then 'estimated'
        when starts_with(c.final_value_methodology, 'R_') then 'ok'
        when c.final_value_methodology = 'A' then 'flagged'
        else 'estimated'
    end as observation_status_key,
    c.source_version,
    c.raw_sha256
from cells as c
left join geo_map as g on c.reporter_code = g.source_code
where c.value is not null
