{{ config(alias='build_nbp_reserves', tags=['gold_block']) }}
{# Gold build stage: NBP official reserve assets (PLG-046) and the template on international reserves and foreign
   currency liquidity (PLG-047), observations of silver.nbp_reserves_reserve_assets and silver.nbp_reserves_liquidity.
   Every Silver value:
   - block reserve_assets: one measure per component x frequency x currency (the unit, mln_<currency>, is part of
     the key): month ends from rez_m (code ending '_m'), year ends from rez_y (official reserve assets, '_a'), so each
     measure_key has one frequency (series_key carries none);
   - block reserves_liquidity: one measure per template line x residual maturity x currency; the gold volume in
     million fine troy ounces is the same on the three sheets (Silver test nbp_reserves_liquidity_complete), so it
     is taken from the PLN sheet only (its unit names no currency and would otherwise repeat one series three times).
   Codes come from Silver (component_code by a closed list; item_code by the template line, checked against its
   label), never from a column position. Poland only (geography 'PL', no breakdown). Values and units as published
   (D33): currencies never converted, nested template lines never summed; observation status 'provisional' where NBP
   marks the period as preliminary ('*'), else 'ok'. #}
with reserve_assets as (
    select
        'reserve_assets' as block_id,
        'NBP official reserve assets' as block_name,
        component_code || '_' || lower(frequency) as measure_code,
        case component_code
            when 'total' then 'Official reserve assets'
            when 'gold' then 'Official reserve assets: monetary gold'
            when 'sdr' then 'Official reserve assets: SDRs'
            when 'imf_reserve_position' then 'Official reserve assets: reserve position in the IMF'
            when 'other' then 'Official reserve assets: other reserve assets'
        end
        || case frequency when 'M' then ', end of month' else ', end of year' end
        || ', million ' || currency_code || ' (NBP)' as measure_name,
        unit_code,
        'million ' || currency_code as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        case when is_preliminary then 'provisional' else 'ok' end as observation_status_key,
        source_version,
        raw_sha256
    from {{ ref('nbp_reserves_reserve_assets') }}
    where cell_status = 'ok' and value is not null
),

liquidity as (
    select
        'reserves_liquidity' as block_id,
        'NBP international reserves and foreign currency liquidity' as block_name,
        item_code || case when maturity_code = 'none' then '' else '_' || maturity_code end as measure_code,
        item_name
        || case maturity_code
            when 'total' then ', total'
            when 'm00_01' then ', up to 1 month'
            when 'm01_03' then ', more than 1 and up to 3 months'
            when 'm03_12' then ', more than 3 months and up to 1 year'
            else ''
        end
        || case
            when unit_code = 'mln_troy_oz' then ' (NBP reserves template)'
            else ', million ' || currency_code || ' (NBP reserves template)'
        end as measure_name,
        unit_code,
        case when unit_code = 'mln_troy_oz' then 'million fine troy ounces' else 'million ' || currency_code end
            as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        'ok' as observation_status_key,
        source_version,
        raw_sha256
    from {{ ref('nbp_reserves_liquidity') }}
    where
        cell_status = 'ok'
        and value is not null
        and (unit_code <> 'mln_troy_oz' or sheet_name = 'PLN')
),

rows_in as (
    select * from reserve_assets
    union all
    select * from liquidity
)

select
    'nbp_reserves' as source_system,
    block_id,
    block_name,
    'nbp_reserves:' || block_id || ':' || unit_code || ':' || measure_code as measure_key,
    measure_name,
    measure_code as measure_codes,
    unit_code,
    unit_name,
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
    observation_status_key,
    source_version,
    raw_sha256
from rows_in
