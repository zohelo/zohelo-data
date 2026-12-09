{{ config(alias='build_nbp_monetary_policy', tags=['gold_block']) }}
{# Gold build stage: NBP central bank interest rates by month (PLG-042), observations of
   silver.nbp_monetary_policy_rates. Every Silver value: block monetary_policy_rates, one measure per item (policy
   rates, reserve requirement ratios, interest on required reserves), monthly, the rate in force at the end of the
   month. Every measure has one frequency (M), so series_key (which carries none) and date_key are unique together.
   Codes come from Silver's closed list (item_code: not_null and accepted_values there), never from a row position.
   Poland only (geography 'PL', no breakdown). Values and unit as published (D33: per cent per annum, no rescaling);
   only cells with a number (cell_status 'ok'). The same policy rates by date of change are nbp_interest_rates
   (PLG-006); these monthly values are NBP's own table and stay a series of this source (O31). #}
select
    'nbp_monetary_policy' as source_system,
    'monetary_policy_rates' as block_id,
    'NBP central bank interest rates (monthly)' as block_name,
    'nbp_monetary_policy:monetary_policy_rates:' || unit_code || ':' || item_code as measure_key,
    item_label || ', end of month (NBP central bank interest rates)' as measure_name,
    item_code as measure_codes,
    unit_code,
    '% per annum' as unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    frequency,
    period_date as date_key,
    period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    value,
    'ok' as observation_status_key,
    source_version,
    raw_sha256
from {{ ref('nbp_monetary_policy_rates') }}
where cell_status = 'ok' and value is not null
