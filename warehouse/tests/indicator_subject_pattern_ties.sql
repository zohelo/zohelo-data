-- indicator_subject (Gold redesign P4, #3665 choice 1): an activated measure matched by two or more indicator_subject
-- rows of its source with patterns of the same, longest length. gold.dim_indicator takes the longest matching
-- measure_key_pattern (empty = every measure of the source); a tie would make the subject area depend on row order,
-- so it fails the build even when the tied rows name the same domain. Make one pattern more specific or drop one row.
-- The rule of tests/indicator_additivity_pattern_ties.sql. The per-block measures (gold.<source>_measures) are not
-- dbt models: their writer checks the same rule (P4 PR 4).
with matches as (
    select
        m.measure_key,
        m.source_system,
        s.domain_key,
        coalesce(s.measure_key_pattern, '') as measure_key_pattern,
        length(coalesce(s.measure_key_pattern, '')) as pattern_length
    from {{ ref('poc_dim_measure') }} as m
    inner join {{ ref('indicator_subject') }} as s
        on
            m.source_system = s.source_system
            and m.measure_key like coalesce(nullif(s.measure_key_pattern, ''), '%')
    where m.activated
),

longest as (
    select
        *,
        max(pattern_length) over (partition by measure_key) as longest_length
    from matches
)

select
    measure_key,
    source_system,
    list(measure_key_pattern || ' → ' || domain_key order by measure_key_pattern) as tied_rows
from longest
where pattern_length = longest_length
group by measure_key, source_system
having count(*) > 1
