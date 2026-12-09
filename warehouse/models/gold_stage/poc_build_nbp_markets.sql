{{ config(alias='build_nbp_markets', tags=['gold_block']) }}
{# Gold build stage: NBP yields on Treasury securities at primary auctions (PLG-043), observations of
   silver.nbp_markets_auction_yields. Every Silver value: block auction_yields, one measure per Treasury line (a bill
   tenor 'tbill_<n>w' or a bond series such as 'ok0128'), dated by the auction (frequency D: an event on a day, the
   date of the auction whose stop-price yield NBP shows). Every measure has one frequency (D), so series_key (which
   carries none) and date_key are unique together; Silver's grain is line_code x auction_date. Codes come from the
   line names by rule in Silver (not_null there), never from a row position. Poland only (geography 'PL', no
   breakdown). Values and unit as published (D33: per cent, no rescaling); only cells with a number (cell_status 'ok').
   Primary-market yields of single lines are not the secondary-market 10-year benchmark (bond_yield_10y), so no KPI
   is mapped from here. #}
select
    'nbp_markets' as source_system,
    'auction_yields' as block_id,
    'NBP Treasury securities yields at primary auctions' as block_name,
    'nbp_markets:auction_yields:' || unit_code || ':' || line_code as measure_key,
    case
        when security_type = 'bill'
            then 'Treasury bills, ' || regexp_extract(line_code, '([0-9]+)', 1) || '-week'
        else 'Treasury bond ' || upper(line_code) || ' (maturity ' || strftime(maturity_date, '%Y-%m-%d') || ')'
    end || ', yield at the stop price of the primary auction (NBP)' as measure_name,
    line_code as measure_codes,
    unit_code,
    '%' as unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    frequency,
    auction_date as date_key,
    strftime(auction_date, '%Y-%m-%d') as period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    value,
    'ok' as observation_status_key,
    source_version,
    raw_sha256
from {{ ref('nbp_markets_auction_yields') }}
where cell_status = 'ok' and value is not null
