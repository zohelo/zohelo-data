-- p7 trial: tests/fact_keys.sql over the five old facts
with facts as (
    select series_key, date_key, value, observation_status_key, source_system, gold_block
    from "r2"."gold"."fact_annual"
    union all
    select series_key, date_key, value, observation_status_key, source_system, gold_block
    from "r2"."gold"."fact_semiannual"
    union all
    select series_key, date_key, value, observation_status_key, source_system, gold_block
    from "r2"."gold"."fact_quarterly"
    union all
    select series_key, date_key, value, observation_status_key, source_system, gold_block
    from "r2"."gold"."fact_monthly"
    union all
    select series_key, date_key, value, observation_status_key, source_system, gold_block
    from "r2"."gold"."fact_daily"
),

faults as (
    select 'series_key is null' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    where f.series_key is null
    union all
    select 'date_key is null' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    where f.date_key is null
    union all
    select 'value is null' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    where f.value is null
    union all
    select 'series_key not in dim_series' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    left join {{ ref('poc_dim_series') }} as s on f.series_key = s.series_key
    where f.series_key is not null and s.series_key is null
    union all
    select 'date_key not in dim_calendar' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    left join {{ ref('poc_dim_calendar') }} as c on f.date_key = c.date_key
    where f.date_key is not null and c.date_key is null
    union all
    select 'observation_status_key not in dim_observation_status' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    left join {{ ref('poc_dim_observation_status') }} as o on f.observation_status_key = o.observation_status_key
    where f.observation_status_key is not null and o.observation_status_key is null
)

select * from faults
