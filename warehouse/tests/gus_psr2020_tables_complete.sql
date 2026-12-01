-- GUS PSR 2020 census tables (warehouse/macros/gus_tables.sql): the one-off workbooks must give exactly the curated
-- table x measure x period combinations, each with all its groups (the breakdown printed across the columns or rows,
-- group_code) and every group with all its areas (17: Poland and the 16 voivodeships; 1: Poland, for the national
-- part 1 table). A title, header, sheet or year row that stops matching, or a layout that loses rows, fails here.
-- One test per Silver model (a test reading another source's table would fail that source's first runs).
with expected (table_code, measure_code, period_year, n_groups, n_areas) as (
    values
    ('farms', 'farms', 2010, 1, 17),
    ('farms', 'farms', 2020, 1, 17),
    ('land', 'agricultural_land', 2020, 1, 17),
    ('average_area', 'average_agricultural_land', 2020, 1, 17),
    ('livestock', 'cattle', 2020, 1, 17),
    ('livestock', 'pigs', 2020, 1, 17)
    {%- for t in [
        ['area_groups', 'farms_area_group', 17, 1], ['area_groups', 'agricultural_land_area_group', 17, 1],
        ['report_holdings_activity', 'holdings', 4, 17], ['report_area_activity', 'average_agricultural_land', 4, 17],
        ['report_holdings_area_group', 'holdings', 12, 17], ['report_land_use', 'land_area', 11, 17],
        ['report_sown_area', 'sown_area', 7, 17], ['report_livestock', 'livestock', 6, 17],
        ['report_livestock_density', 'livestock_per_100_ha', 6, 17], ['report_fertilisers', 'fertiliser_use', 5, 17],
        ['report_fertilisers_per_ha', 'fertiliser_use_per_ha', 5, 17],
        ['report_machines_count', 'machines', 7, 17], ['report_machines', 'machines_per_100_holdings', 7, 17],
        ['report_household_income', 'households_with_holder', 5, 17],
    ] %}{% for year in [2010, 2020] %},
    ('{{ t[0] }}', '{{ t[1] }}', {{ year }}, {{ t[2] }}, {{ t[3] }})
    {%- endfor %}{% endfor %}
),

per_group as (
    select
        table_code,
        measure_code,
        period_year,
        group_code,
        count(distinct area_name) as n_areas
    from {{ ref('gus_psr2020_tables') }}
    group by all
),

counts as (
    select
        table_code,
        measure_code,
        period_year,
        count(*) as n_groups,
        min(n_areas) as min_areas,
        max(n_areas) as max_areas
    from per_group
    group by all
)

select
    coalesce(e.table_code, c.table_code) as table_code,
    coalesce(e.measure_code, c.measure_code) as measure_code,
    coalesce(e.period_year, c.period_year) as period_year,
    c.n_groups,
    c.min_areas,
    c.max_areas,
    e.n_groups as expected_groups,
    e.n_areas as expected_areas
from expected as e
full outer join counts as c
    on e.table_code = c.table_code and e.measure_code = c.measure_code and e.period_year = c.period_year
where
    e.table_code is null
    or c.table_code is null
    or c.n_groups <> e.n_groups
    or c.min_areas <> e.n_areas
    or c.max_areas <> e.n_areas
