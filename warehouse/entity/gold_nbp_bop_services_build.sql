-- Gold build stage of NBP's international trade in services by partner and item (register PLG-048), by rule
-- (docs/gold-coverage.md): every value of silver.nbp_bop_services in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations:
--   silver      the data files of silver.nbp_bop_services (flow × year × partner × EBOPS item, million PLN)
--   measure_key = nbp_bop:nbp_bop_services:mln_pln:<flow>:<item code>@A: flow (credit = exports, debit = imports, net)
--                 and the EBOPS item code as published are one measure; one frequency (A). Items and their parent
--                 items (S and its components) are separate measures: a sum over measures double-counts.
--   unit        = million PLN, as published (mln_pln; D33)
--   breakdown   = {"partner": <partner name as published>}; 'World' is the total (is_total). Aggregate partners
--                 (EU, euro area, continents) and their member countries are separate series.
--   date_key    = 1 January of the year; period_label the year
--   geography   = Poland (PL): the reporter of the trade; the partner is the breakdown
--   status      = ok: the workbook carries no flags
-- Not loaded: a record without a value (Silver has no row for it) or one whose value is not a number (cell_status
-- 'unparsed', which fails Silver's accepted_values). Nothing is 0-filled; published zeros are kept.
-- The curated stage poc_build_nbp_bop (block services, its own keys) stays the KPI layer.
select
    'nbp_bop' as source_system,
    'nbp_bop_services' as block_id,
    'NBP international trade in services by partner and item, every flow and item' as block_name,
    'nbp_bop:nbp_bop_services:mln_pln:' || lower(s.flow) || ':' || s.item_code || '@A' as measure_key,
    'International trade in services, '
    || case s.flow when 'Credit' then 'exports (credit)' when 'Debit' then 'imports (debit)' else 'net' end
    || ' — ' || s.item_code || ' ' || s.item_name || ' — million PLN' as measure_name,
    lower(s.flow) || ':' || s.item_code as measure_codes,
    'mln_pln' as unit_code,
    'million PLN' as unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    'A' as frequency,
    s.date_key,
    cast(s.year as varchar) as period_label,
    cast(to_json(map(['partner'], [s.partner_name])) as varchar) as breakdown_json,
    cast(to_json(map(['partner'], [s.partner_name])) as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    s.partner_name = 'World' as is_total,
    s.value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
where
    s.cell_status = 'ok'
    and s.value is not null
    and not isnan(s.value)
    and not isinf(s.value)
    and s.date_key is not null
