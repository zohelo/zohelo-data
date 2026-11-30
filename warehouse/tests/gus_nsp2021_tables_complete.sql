-- GUS NSP 2021 census tables (warehouse/macros/gus_tables.sql): the one-off workbooks must give exactly the curated
-- measure x period combinations (26, 442 rows: 8 population and labour, 18 housing), each with all 17 areas
-- (Poland and the 16 voivodeships). A title, header or block that stops matching, or a layout that loses the voivodeship rows, fails
-- here. One test per Silver model (a test reading another source's table would fail that source's first runs).
with expected (measure_code, period_year) as (
    values
    ('population', 2011),
    ('population', 2021),
    ('population_urban', 2021),
    ('population_rural', 2021),
    ('urban_share', 2021),
    ('activity_rate', 2021),
    ('employment_rate', 2021),
    ('unemployment_rate', 2021),
    ('dwellings', 2011), ('dwellings', 2021),
    ('rooms', 2011), ('rooms', 2021),
    ('floor_area', 2011), ('floor_area', 2021),
    ('population_in_dwellings', 2011), ('population_in_dwellings', 2021),
    ('rooms_per_dwelling', 2011), ('rooms_per_dwelling', 2021),
    ('persons_per_dwelling', 2011), ('persons_per_dwelling', 2021),
    ('persons_per_room', 2011), ('persons_per_room', 2021),
    ('floor_area_per_dwelling', 2011), ('floor_area_per_dwelling', 2021),
    ('floor_area_per_person', 2011), ('floor_area_per_person', 2021)
),

counts as (
    select
        measure_code,
        period_year,
        count(distinct area_name) as n
    from {{ ref('gus_nsp2021_tables') }}
    group by all
)

select
    coalesce(e.measure_code, c.measure_code) as measure_code,
    coalesce(e.period_year, c.period_year) as period_year,
    coalesce(c.n, 0) as found,
    case when e.measure_code is null then 0 else 17 end as expected
from expected as e
full outer join counts as c on e.measure_code = c.measure_code and e.period_year = c.period_year
where coalesce(c.n, 0) <> case when e.measure_code is null then 0 else 17 end
