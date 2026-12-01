-- cez_ari_weekly: every area code is a 4-digit TERYT powiat code, every week label is a real ISO week (its Monday
-- gives the label back), every week names all 380 powiats and all 18 age groups and lacks at most 10 of the 6,840
-- cells, the weeks run without a gap, ARI events never exceed all medical events, and the newest file is one file.
-- Absent cells: the file of 16 Sep 2024 lacks 6 cells in 5 weeks (Dev trial 46569051594) and holds no cell with 0
-- medical events, so a powiat x age group with no event in a week presumably has no row; absent stays absent (no row
-- in Silver or Gold), never 0. Reads only this model; no rows at all is the source before its first load. Returns
-- one row per failed rule.
with w as (
    select * from {{ ref('cez_ari_weekly') }}
),

weeks as (
    select
        week_start,
        count(distinct area_code) as powiats,
        count(distinct age_group) as age_groups,
        count(*) as cells
    from w
    group by week_start
),

checks as (
    select 'area code not a powiat code: ' || area_code_published as problem
    from w
    where not regexp_full_match(area_code, '[0-3][0-9][0-9][0-9]')
    union all
    select 'week label not an ISO week: ' || period_label
    from w
    where week_start is null or strftime(week_start, '%G-%V') <> period_label
    union all
    select 'week without 380 powiats x 18 age groups: ' || week_start || ' ' || powiats || ' x ' || age_groups
        || ', ' || cells || ' cells'
    from weeks
    where powiats <> 380 or age_groups <> 18 or cells < 380 * 18 - 10
    union all
    select 'weeks with a gap: ' || count(*) || ' weeks from ' || min(week_start) || ' to ' || max(week_start)
    from weeks
    having count(*) <> date_diff('day', min(week_start), max(week_start)) // 7 + 1
    union all
    select 'ARI events above all events: ' || period_label || ' ' || area_code || ' ' || age_group
    from w
    where ari_events > all_events
    union all
    select 'several files: ' || count(distinct raw_sha256)
    from w
    having count(distinct raw_sha256) > 1
)

select problem from checks
