-- Gold build stage of NBP's monetary and MFI balance-sheet statistics (registers PLG-004, PLG-005), by rule
-- (docs/gold-coverage.md; rule in docs/sources/nbp_monetary.md "Gold by rule"): every published value of
-- silver.nbp_monetary_series, every item of every table of the eight workbooks, in the common observation shape (the
-- 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one
-- block. Relations:
--   silver      the data files of silver.nbp_monetary_series (workbook × sheet × table × item code × item label ×
--               month)
--   measure_key = nbp_monetary:nbp_monetary_series:<unit>:<workbook>:<sheet>:<table_no>:<item code>[:<item label>]@M:
--                 workbook, sheet, table and the column number NBP prints above the data (item_code, never the column
--                 position) are the measure. Where NBP prints one number on several columns of a table (Silver
--                 code_repeated: five bank sheets number their totals 3-5 again), the item label follows the code,
--                 so each published column stays its own measure. Stocks, monthly changes and growth rates are on
--                 their own sheets, so they are separate measures; components and their totals are separate
--                 measures too (a sum over measures double-counts).
--   unit        = as published (D33): PLN million (mln_pln) or per cent (pct, the growth-rate sheets), from the table
--                 title; nothing is rescaled
--   breakdown   = none ('{}', is_total): counterparty, instrument, currency and maturity are columns of NBP's tables,
--                 so they are part of the item, as published
--   date_key    = the first day of the month (Silver period_date), frequency M; period_label 2026-10
--   geography   = Poland (PL): national figures
--   status      = `ok`: the workbooks carry no flags (as the curated stage)
-- Not loaded: a cell without a number (Silver cell_status 'not_available', the published 'n/a', with value null;
-- nothing is 0-filled, published zeros are loaded), a value that is not a finite number, and a month that ends after
-- the day of the file's version (Last-Modified; a month not yet over is not an observation; none so far). Silver's
-- grain (unique workbook × sheet × table × item code × item label × month) makes one row per series_key × date_key.
-- The curated stage poc_build_nbp_monetary (nine items, its own keys) stays the KPI layer.
with obs as (
    select s.*
    from silver as s
    where
        s.cell_status = 'ok'
        and s.value is not null
        and not isnan(s.value)
        and not isinf(s.value)
        and s.period_date is not null
        -- source_version is the workbook's Last-Modified, 20261118T…Z
        and s.period_end <= coalesce(cast(try_strptime(left(s.source_version, 8), '%Y%m%d') as date), s.period_end)
)

select
    'nbp_monetary' as source_system,
    'nbp_monetary_series' as block_id,
    'NBP monetary and MFI balance-sheet statistics, every item of every table' as block_name,
    'nbp_monetary:nbp_monetary_series:' || o.unit_code || ':' || o.entity || ':' || o.sheet_name || ':'
    || cast(o.table_no as varchar) || ':' || o.item_code
    || case when o.code_repeated then ':' || o.item_label else '' end
    || '@M' as measure_key,
    o.item_label || ' — ' || o.table_title || ' (' || o.entity || ' ' || o.sheet_name || ', NBP, monthly)'
        as measure_name,
    o.entity || ':' || o.sheet_name || ':' || cast(o.table_no as varchar) || ':' || o.item_code as measure_codes,
    o.unit_code,
    case o.unit_code when 'mln_pln' then 'PLN million' when 'pct' then '%' else o.unit_code end as unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    'M' as frequency,
    o.period_date as date_key,
    strftime(o.period_date, '%Y-%m') as period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    o.value,
    'ok' as observation_status_key,
    o.source_version,
    o.raw_sha256
from obs as o
