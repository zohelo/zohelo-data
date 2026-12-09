{{ config(alias='build_nbp_bop', tags=['gold_block']) }}
{# Gold build stage: NBP balance of payments (bop_m monthly, bop_q quarterly) and international investment
   position (iip_q, end of quarter) of Poland from silver.nbp_bop_observations, in million PLN and million
   EUR (the USD sheets stay in Silver). One measure per workbook × currency × item (one frequency each); no
   breakdowns. IIP components and their parent totals (assets.direct_investment and its equity / debt
   instruments) are separate measures: a sum over measures double-counts.
   Status: the workbooks carry no flags; NBP revises the newest period with the next release, so the newest
   period of each workbook is provisional, every earlier one ok.
   Block services (PLG-048, silver.nbp_bop_services): international trade in services by partner and EBOPS item,
   annual, million PLN as published (D33). One measure per flow (credit = exports, debit = imports, net) x item, one
   frequency (A); the partner is the breakdown (name as published, {"partner": ...}); 'World' is the total
   (is_total). Partners that are aggregates (World, EU, euro area, continents) and their member countries are separate
   series: a sum over partners double-counts, as does a sum over items (S is the total of the items). Status ok: the
   workbook carries no flags. #}
with obs as (
    select
        *,
        max(date_key) over (partition by entity) as newest_date
    from {{ ref('nbp_bop_observations') }}
    where currency in ('PLN', 'EUR') and value is not null and date_key is not null
)

select
    'nbp_bop' as source_system,
    entity as block_id,
    case entity
        when 'bop_m' then 'NBP balance of payments, monthly'
        when 'bop_q' then 'NBP balance of payments, quarterly'
        else 'NBP international investment position, quarterly'
    end as block_name,
    'nbp_bop:' || entity || ':' || currency || ':' || item_code as measure_key,
    case entity
        when 'iip_q' then 'International investment position (NBP)'
        else 'Balance of payments (NBP)'
    end
    || ' — '
    -- the English half of the bilingual label ("Rachunek bieżący / Current account"), else the item code
    || coalesce(nullif(trim(regexp_extract(item_label, '/\s*([^/]+)$', 1)), ''), item_code)
    || ' — million '
    || currency as measure_name,
    currency || ':' || item_code as measure_codes,
    'mln_' || lower(currency) as unit_code,
    'million ' || currency as unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    frequency,
    date_key,
    period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    value,
    case when date_key = newest_date then 'provisional' else 'ok' end as observation_status_key,
    source_version,
    raw_sha256
from obs

union all

select
    'nbp_bop' as source_system,
    'services' as block_id,
    'NBP international trade in services by partner and item, annual' as block_name,
    'nbp_bop:services:PLN:' || lower(flow) || ':' || item_code as measure_key,
    'International trade in services (NBP) — '
    || case flow when 'Credit' then 'exports (credit)' when 'Debit' then 'imports (debit)' else 'net' end
    || ' — ' || item_code || ' ' || item_name || ' — million PLN' as measure_name,
    lower(flow) || ':' || item_code as measure_codes,
    unit_code,
    'million PLN' as unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    frequency,
    date_key,
    cast(year as varchar) as period_label,
    cast(to_json(map(['partner'], [partner_name])) as varchar) as breakdown_json,
    cast(to_json(map(['partner'], [partner_name])) as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    partner_name = 'World' as is_total,
    value,
    'ok' as observation_status_key,
    source_version,
    raw_sha256
from {{ ref('nbp_bop_services') }}
where cell_status = 'ok' and value is not null
