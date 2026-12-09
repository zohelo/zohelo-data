-- indicator_additivity (Gold redesign P2, #3633 item 8): an activated measure matched by two or more
-- indicator_additivity rows of its source with patterns of the same, longest length. gold.dim_indicator takes the
-- longest matching measure_key_pattern (empty = every measure of the source); a tie would make the additivity depend
-- on row order. Make one pattern more specific or drop one row. The rule of tests/unit_map_pattern_ties.sql.
with matches as (
    select
        m.measure_key,
        m.source_system,
        ia.additivity,
        coalesce(ia.measure_key_pattern, '') as measure_key_pattern,
        length(coalesce(ia.measure_key_pattern, '')) as pattern_length
    from {{ ref('poc_dim_measure') }} as m
    inner join {{ ref('indicator_additivity') }} as ia
        on
            m.source_system = ia.source_system
            and m.measure_key like coalesce(nullif(ia.measure_key_pattern, ''), '%')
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
    list(measure_key_pattern || ' → ' || additivity order by measure_key_pattern) as tied_rows
from longest
where pattern_length = longest_length
group by measure_key, source_system
having count(*) > 1
