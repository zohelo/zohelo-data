-- Subject area, domain and additivity of each measure of ONE block (Gold redesign P4, #3665 choices 1, 5 and 6): the
-- rules of gold.dim_indicator (models/gold/poc_dim_indicator.sql), applied to the rule-key measures of a per-block
-- source. Kept as a table `assignment` before gold_measures.sql (warehouse/observations.py TABLES `prepare`) and run
-- by the plan over the measures Gold holds, so a changed row of the lists rebuilds exactly the blocks whose measures
-- it changes (the pairs digest in the block's recipe). Relations (the source's rows of each list, written once per
-- run by observations.export_assignment):
--   build             the block's build stage (only measure_key and unit_code are read)
--   subject_rows      seed_rows/indicator_subject: measure_key_pattern, domain_key (LIKE; empty = every measure)
--   domains           seeds/domain.csv: domain_key, subject_area (a group or subgroup names its subject area)
--   additivity_rows   seed_rows/indicator_additivity: measure_key_pattern, additivity
--   unit_rows         seed_rows/unit_map: unit_code, measure_key_pattern, unit_key (the conformed unit)
--   units             seed_rows/unit: unit_key, is_rate
-- domain_key, subject_area: the subject row with the longest matching pattern names the domain, whose subject area is
-- the measure's; no row (or a domain without one) is '_U', and the measure stays in gold.<source>_observations.
-- additivity: the declared row with the longest matching pattern ('declared'); else non_additive when the conformed
-- unit is a rate ('unit_rate'); else unknown ('none'). Two rows of the longest length (a tie) make the subject area or
-- the additivity '!tie': the writer rejects the block (the rule of tests/indicator_subject_pattern_ties.sql and
-- indicator_additivity_pattern_ties.sql for the curated measures). One unit code per measure (the lowest, as the
-- measure key names one unit).
with measures as (
    select
        measure_key,
        min(unit_code) as unit_code
    from build
    group by measure_key
),

subject_matches as (
    select
        m.measure_key,
        s.domain_key,
        length(coalesce(s.measure_key_pattern, '')) as pattern_length,
        max(length(coalesce(s.measure_key_pattern, ''))) over (partition by m.measure_key) as longest_length
    from measures as m
    inner join subject_rows as s on m.measure_key like coalesce(nullif(s.measure_key_pattern, ''), '%')
),

subjects as (
    select
        measure_key,
        min(domain_key) as domain_key,
        count(*) as tied
    from subject_matches
    where pattern_length = longest_length
    group by measure_key
),

additivity_matches as (
    select
        m.measure_key,
        a.additivity,
        length(coalesce(a.measure_key_pattern, '')) as pattern_length,
        max(length(coalesce(a.measure_key_pattern, ''))) over (partition by m.measure_key) as longest_length
    from measures as m
    inner join additivity_rows as a on m.measure_key like coalesce(nullif(a.measure_key_pattern, ''), '%')
),

declared as (
    select
        measure_key,
        min(additivity) as additivity,
        count(*) as tied
    from additivity_matches
    where pattern_length = longest_length
    group by measure_key
),

conformed as (
    select
        m.measure_key,
        arg_max(u.unit_key, length(coalesce(u.measure_key_pattern, ''))) as unit_key
    from measures as m
    inner join unit_rows as u
        on
            m.unit_code = u.unit_code
            and m.measure_key like coalesce(nullif(u.measure_key_pattern, ''), '%')
    group by m.measure_key
)

select
    m.measure_key,
    m.unit_code,
    case
        when s.tied > 1 then '!tie'
        when nullif(d.subject_area, '') is not null then s.domain_key
        else '_U'
    end as domain_key,
    case
        when s.tied > 1 then '!tie'
        when nullif(d.subject_area, '') is not null then d.subject_area
        else '_U'
    end as subject_area,
    case
        when a.tied > 1 then '!tie'
        when a.additivity is not null then a.additivity
        when lower(cast(un.is_rate as varchar)) = 'true' then 'non_additive'
        else 'unknown'
    end as additivity,
    case
        when a.additivity is not null then 'declared'
        when lower(cast(un.is_rate as varchar)) = 'true' then 'unit_rate'
        else 'none'
    end as additivity_basis
from measures as m
left join subjects as s on m.measure_key = s.measure_key
left join domains as d on s.domain_key = d.domain_key
left join declared as a on m.measure_key = a.measure_key
left join conformed as c on m.measure_key = c.measure_key
left join units as un on coalesce(c.unit_key, case when m.unit_code in ('_Z', '_U') then m.unit_code end) = un.unit_key
