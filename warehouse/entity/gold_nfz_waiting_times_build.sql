-- Gold build stage of the NFZ waiting times (API Terminy Leczenia v1.4, register PLS-015), by rule
-- (docs/gold-coverage.md; rule in docs/sources/nfz_waiting_times.md "Gold by rule"): every published statistic of
-- every queue entry of silver.nfz_waiting_times_queues (the newest complete monthly snapshot) in the common
-- observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the
-- table's files as one block. Relations:
--   silver      the data files of silver.nfz_waiting_times_queues (one queue entry: provider x place x benefit x case,
--               grain queue_id)
--   geo_map     gold.map_geography rows of nfz_waiting_times (the static rows of macros/sources/nfz_waiting_times.sql:
--               NFZ branch n -> voivodeship TERC 2n, '00' -> PL; never Silver)
--   block_id    = nfz_waiting_times_queues (the Silver table)
--   measure_key = nfz_waiting_times:nfz_waiting_times_queues:<unit>:<statistic>.case<1|2>@M, statistic one of
--                 awaiting (persons awaiting at the end of the statistics month, persons), removed (persons removed
--                 from the list in that month, persons), average_period (the provider's average waiting period of
--                 that month, days) and computed_average_period (NFZ's computed average waiting period, days); case 1
--                 stable, 2 urgent; every key has one frequency (M)
--   geography   = the NFZ branch that lists the queue (province_code, = voivodeship), as in the curated counts; the
--                 place's own TERYT code is in the breakdown
--   breakdown   = {"benefit": <benefit as published>, "provider": <NFZ provider code>, "place": <TERYT code of the
--                 place>, "queue": <queue_id>}; queue_id is the grain of Silver, so each queue entry is its own series
--                 and is never a total. A list shown at several places (many_places Y) is one series per place, as the
--                 API publishes it; nothing is summed or deduplicated here (the curated counts do that)
--   value       = as published (D33: persons, days; never rescaled)
--   date_key    = the first day of the statistics month the provider reports for (statistics_month) for awaiting,
--                 removed and average_period; the first day of the month of NFZ's computation date (computed_update)
--                 for computed_average_period; period_label YYYY-MM
--   status      = ok
-- Not loaded (never 0): a statistic the API does not publish (null); a value whose month is missing or not a date; the
-- forecast time to the benefit (pcus, published text, and a forecast, not an observation) and the place's
-- accessibility flags (attributes, kept in Silver); an average_period of 0 when the month removed nobody (removed 0:
-- no one left the list, so there is no waiting period to average; the 0 is the API's placeholder, not a measured
-- period).
with stats as (
    select
        s.*,
        try_cast(left(cast(s.computed_update as varchar), 10) as date) as computed_date
    from silver as s
),

cells as (
    select
        st.*,
        v.statistic,
        v.unit_code,
        v.value_month,
        v.cell_value
    from stats as st
    cross join lateral (
        values
        ('awaiting', 'persons', st.statistics_month, st.awaiting),
        ('removed', 'persons', st.statistics_month, st.removed),
        (
            'average_period',
            'days',
            st.statistics_month,
            case when not (st.average_period_days = 0 and st.removed = 0) then st.average_period_days end
        ),
        ('computed_average_period', 'days', date_trunc('month', st.computed_date)::date, st.computed_average_period_days)
    ) as v (statistic, unit_code, value_month, cell_value)
)

select
    'nfz_waiting_times' as source_system,
    'nfz_waiting_times_queues' as block_id,
    'NFZ waiting lists: every queue entry of the newest monthly snapshot (API Terminy Leczenia)' as block_name,
    'nfz_waiting_times:nfz_waiting_times_queues:'
    || c.unit_code
    || ':'
    || c.statistic
    || '.case'
    || cast(c.case_code as varchar)
    || '@M' as measure_key,
    case c.statistic
        when 'awaiting' then 'Persons awaiting at the end of the statistics month'
        when 'removed' then 'Persons removed from the waiting list in the statistics month'
        when 'average_period' then 'Average waiting period reported by the provider for the statistics month'
        when 'computed_average_period' then 'Average waiting period computed by NFZ'
    end
    || ', per NFZ waiting list (provider x place x benefit), '
    || case c.case_code when 1 then 'stable case' when 2 then 'urgent case' end as measure_name,
    c.statistic || '|case' || cast(c.case_code as varchar) as measure_codes,
    c.unit_code,
    c.unit_code as unit_name,
    c.province_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'M' as frequency,
    c.value_month as date_key,
    strftime(c.value_month, '%Y-%m') as period_label,
    cast(
        json_object('benefit', c.benefit, 'provider', c.provider_code, 'place', c.teryt_place, 'queue', c.queue_id)
        as varchar
    ) as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    cast(c.cell_value as double) as value,
    'ok' as observation_status_key,
    c.source_version,
    c.raw_sha256
from cells as c
left join geo_map as g on c.province_code = g.source_code
where c.cell_value is not null and c.value_month is not null
