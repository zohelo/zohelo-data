-- sw_statistics: every monthly workbook gives table 1 whole (4 categories x total and women = 8 rows), the core rows
-- of table 4 (registered and actual capacity and persons held, residential occupancy), and a table 2 whose total
-- equals table 1's total and whose districts add up to its total in every column. A layout change, a sheet title
-- found twice or a header date that is not the month's last day fails here instead of thinning Gold silently. One
-- test per Silver model (it reads only this model); no rows at all is the source before its first load.
-- Known gap, as published: the October 2021 workbook dates its capacity column 31.10.2010 (cell F4 = 40482, Dev probe
-- 46475066475; persons held and occupancy are dated 31.10.2021), so its five capacity rows are not read and not
-- required.
with m as (
    select * from {{ ref('sw_statistics_monthly') }}
),

entities as (
    select distinct entity from m
),

required as (
    select
        e.entity,
        r.table_code,
        r.measure_code,
        r.sex_code
    from entities as e
    cross join (
        values
        ('t1_population', 'total', 'T'), ('t1_population', 'total', 'F'),
        ('t1_population', 'pretrial', 'T'), ('t1_population', 'pretrial', 'F'),
        ('t1_population', 'convicted', 'T'), ('t1_population', 'convicted', 'F'),
        ('t1_population', 'punished', 'T'), ('t1_population', 'punished', 'F'),
        ('t2_districts', 'total', 'T'),
        ('t4_capacity', 'capacity_registered', 'T'), ('t4_capacity', 'held_registered', 'T'),
        ('t4_capacity', 'capacity_actual', 'T'), ('t4_capacity', 'held_actual', 'T'),
        ('t4_capacity', 'occupancy_residential', 'T')
    ) as r (table_code, measure_code, sex_code)
),

missing as (
    select
        'missing ' || q.table_code || ' ' || q.measure_code || ' ' || q.sex_code || ' in ' || q.entity as problem,
        1 as found
    from required as q
    left join m
        on
            q.entity = m.entity and q.table_code = m.table_code and q.measure_code = m.measure_code
            and q.sex_code = m.sex_code and m.breakdown_code = 'total' and m.cell_status = 'ok'
    where
        m.entity is null
        and not (q.entity = '2021-10' and q.table_code = 't4_capacity' and starts_with(q.measure_code, 'capacity_'))
),

t2_vs_t1 as (
    select
        'table 2 total differs from table 1 in ' || a.entity as problem,
        a.value - b.value as found
    from m as a
    inner join m as b
        on a.entity = b.entity and b.table_code = 't1_population' and b.measure_code = 'total' and b.sex_code = 'T'
    where a.table_code = 't2_districts' and a.measure_code = 'total' and a.breakdown_code = 'total'
        and a.value <> b.value
),

districts as (
    select
        entity,
        measure_code,
        sum(value) filter (where breakdown_code <> 'total') as district_sum,
        max(value) filter (where breakdown_code = 'total') as total
    from m
    where table_code = 't2_districts'
    group by entity, measure_code
)

select * from missing
union all
select * from t2_vs_t1
union all
select
    'table 2 districts do not add up: ' || measure_code || ' in ' || entity as problem,
    district_sum - total as found
from districts
where district_sum is distinct from total
