-- Gold series of ONE block (docs/gold-coverage.md): one row per time series of the block's build stage
-- (`build`), with the columns of gold.dim_series plus the block's version. The breakdown is the key breakdown_sk of
-- the block's combination dimension (`combinations`: gold_breakdown_combinations.sql, written as
-- gold.<source>_breakdown; Gold redesign P3, #3649), joined by the series' dataset (the marked expression, put in
-- place by warehouse/observations.py: the block, or the finer part of it the source declares) and breakdown text; a
-- series whose rows fall in two datasets repeats its series_key and the block is rejected. series_key still holds the
-- build stage's breakdown text, so no series_key changes. sex_key is the combination's conformed sex key (gold_stage.map_sex; `_Z` without a sex slot
-- or for a measure the block does not break down by sex, `_T` its total or no pair of it, `_X` for a code without an
-- exact row; gold_breakdown_combinations.sql). Rows are ordered by breakdown_sk, measure_key and geography_key, so
-- the key columns run-length encode (P3 PR 4 Dev trial 48340135381: the smallest of the three layouts measured).
-- Grouped by the parts of series_key, with no text aggregate but the picks: at 165 M rows and 11 M series (Eurostat
-- NAIO_10_FCP_*) a group by the series_key text with any_value() of the text columns spills for 17 minutes, this
-- form takes under 2. The block's source and id are one per block; a series' frequency and unit are one kind, the
-- lowest when a series had two.
with block as (
    select
        any_value(source_system) as source_system,
        any_value(block_id) as block_id
    from build
),

kinds as (  -- the block's (frequency, unit) pairs, so a series aggregates a number, not two texts
    select
        frequency,
        unit_code,
        row_number() over (order by frequency, unit_code) as kind
    from (select distinct frequency, unit_code from build)
),

series as (
    select
        b.dataset_key,
        b.measure_key,
        b.geography_key,
        case when b.geography_key = '_X' then coalesce(b.geography_source_code, '') end as geography_part,
        b.breakdown_json,
        min(k.kind) as kind,
        bool_and(b.is_total) as is_total,
        min(b.date_key) as first_date,
        max(b.date_key) as last_date,
        count(*) as points,
        -- picked, not any row's: a series can join cells of several area codes (GUS BDL units of one area) and of
        -- several files (GUS DBW: one file per year), so the newest period's code and the newest version
        arg_max(b.geography_source_code, (b.date_key, b.geography_source_code)) as geography_source_code,
        max(b.source_version) as source_version,
        arg_max(b.raw_sha256, (coalesce(b.source_version, ''), b.raw_sha256)) as raw_sha256
    from (select *, (/* breakdown_dataset */ source_system || ':' || block_id) as dataset_key from build) as b
    inner join kinds as k
        on b.frequency is not distinct from k.frequency and b.unit_code is not distinct from k.unit_code
    group by b.dataset_key, b.measure_key, b.geography_key, geography_part, b.breakdown_json
)

select
    s.measure_key
    || '|'
    || s.geography_key
    || coalesce(':' || s.geography_part, '')
    || '|'
    || s.breakdown_json as series_key,
    s.measure_key,
    s.geography_key,
    bl.source_system,
    bl.block_id,
    k.frequency,
    k.unit_code as unit_key,
    c.sex_key,
    s.is_total,
    s.first_date,
    s.last_date,
    s.points,
    s.geography_source_code,
    s.source_version,
    s.raw_sha256,
    c.breakdown_sk
from series as s
cross join block as bl
inner join kinds as k on s.kind = k.kind
left join combinations as c on s.dataset_key = c.dataset_key and s.breakdown_json = c.breakdown_json
order by c.breakdown_sk, s.measure_key, s.geography_key, s.geography_part, s.breakdown_json
