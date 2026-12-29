-- Which Polish region of one NUTS version became which in the next (DIM-003).
-- Reads the list nuts_pl only: current regions of 2021 and 2024, and the rows new in 2027.
with current_regions as (
    select
        nuts_code,
        nuts_level,
        geography_key
    from {{ ref('nuts_pl') }}
    where relation = 'current'
),

-- one row for each key that a new region names in related_keys
named_keys as (
    select
        nuts_level,
        geography_key as to_key,
        nuts_code as to_code,
        unnest(string_split(related_keys, ' ')) as named_key
    from {{ ref('nuts_pl') }}
    where relation = 'from_2027'
),

-- the current regions that are split in 2027, with each new part
parts as (
    select
        c.nuts_code as from_code,
        n.to_code,
        c.geography_key as from_key,
        n.to_key
    from named_keys as n
    inner join current_regions as c
        on n.named_key = c.geography_key and n.nuts_level = c.nuts_level
)

select
    '2021' as from_version,
    c.nuts_code as from_code,
    '2024' as to_version,
    c.nuts_code as to_code,
    'same area' as match_kind,
    c.geography_key as from_key,
    c.geography_key as to_key
from current_regions as c

union all

select
    '2024' as from_version,
    c.nuts_code as from_code,
    '2027' as to_version,
    c.nuts_code as to_code,
    'same area' as match_kind,
    c.geography_key as from_key,
    c.geography_key as to_key
from current_regions as c
where c.geography_key not in (select p.from_key from parts as p)

union all

select
    '2024' as from_version,
    p.from_code,
    '2027' as to_version,
    p.to_code,
    'part of' as match_kind,
    p.from_key,
    p.to_key
from parts as p
