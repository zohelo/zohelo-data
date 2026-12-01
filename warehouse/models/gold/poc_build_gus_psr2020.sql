{{ config(alias='build_gus_psr2020', tags=['gold_block']) }}
{# Gold build stage: GUS PSR 2020 agricultural census (register PLS-006), annual observations of
   silver.gus_psr2020_tables. Blocks (#2922):
   - 'agricultural_census_2020': "Charakterystyka gospodarstw rolnych w 2020 r.", part 2 (holdings 2010 and 2020,
     agricultural land, average area, cattle, pigs by voivodeship) and part 1 TABL. 1 (Poland by area group of
     agricultural land, 2010 and 2020; own measures farms_area_group and agricultural_land_area_group, so the
     part 2 measures and their KPIs are unchanged);
   - 'agricultural_census_report': the voivodeship tables of the "Raport z wyników" annex, 2010 and 2020, values as
     printed (thousands where the table says so).
   One measure_key per measure and unit (frequency A only; the census year is the period). The breakdown printed
   across the columns or rows (Silver group_code) goes to breakdown_json under the table's dimension ('_T', the
   table's total, is {} and is_total); a measure without a total column (livestock, fertilisers, machines, income
   sources) has no is_total row. The area is the voivodeship name or 'polska', mapped in poc_map_geography (TERYT
   names). Rows without a value are not loaded; a stored 0 (less than half a unit) is 'flagged'. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'gus_psr2020'
),

-- every Silver table belongs to one block and one breakdown dimension; a table_code without a row here stays out of
-- Gold (the trial counts Silver rows against Gold rows)
tables (table_code, block_id, dimension) as (
    values
    ('farms', 'agricultural_census_2020', ''),
    ('land', 'agricultural_census_2020', ''),
    ('average_area', 'agricultural_census_2020', ''),
    ('livestock', 'agricultural_census_2020', ''),
    ('area_groups', 'agricultural_census_2020', 'area_group'),
    ('report_holdings_activity', 'agricultural_census_report', 'activity'),
    ('report_area_activity', 'agricultural_census_report', 'activity'),
    ('report_holdings_area_group', 'agricultural_census_report', 'area_group'),
    ('report_land_use', 'agricultural_census_report', 'land_use'),
    ('report_sown_area', 'agricultural_census_report', 'crop'),
    ('report_livestock', 'agricultural_census_report', 'animal'),
    ('report_livestock_density', 'agricultural_census_report', 'animal'),
    ('report_fertilisers', 'agricultural_census_report', 'fertiliser'),
    ('report_fertilisers_per_ha', 'agricultural_census_report', 'fertiliser'),
    ('report_machines_count', 'agricultural_census_report', 'machine'),
    ('report_machines', 'agricultural_census_report', 'machine'),
    ('report_household_income', 'agricultural_census_report', 'income_source')
),

blocks (block_id, block_name) as (
    values
    ('agricultural_census_2020', 'GUS PSR 2020 agricultural census (holdings by voivodeship)'),
    ('agricultural_census_report', 'GUS PSR 2020 agricultural census: results report annex (2010 and 2020)')
),

-- one name per block x measure; a measure without a row here has no name and fails the trial's name check
names (block_id, measure_code, measure_name) as (
    values
    ('agricultural_census_2020', 'farms', 'Agricultural holdings, census (2020; 2010)'),
    ('agricultural_census_2020', 'agricultural_land', 'Agricultural land of holdings, census 2020 (ha)'),
    (
        'agricultural_census_2020', 'average_agricultural_land',
        'Average agricultural land per holding, census 2020 (ha)'
    ),
    ('agricultural_census_2020', 'cattle', 'Cattle in holdings, census 2020 (heads)'),
    ('agricultural_census_2020', 'pigs', 'Pigs in holdings, census 2020 (heads)'),
    (
        'agricultural_census_2020', 'farms_area_group',
        'Agricultural holdings by area group of agricultural land, census (2020; 2010)'
    ),
    (
        'agricultural_census_2020', 'agricultural_land_area_group',
        'Agricultural land of holdings by area group, census (2020; 2010) (ha)'
    ),
    (
        'agricultural_census_report', 'holdings',
        'Agricultural holdings by type of activity and area group, census (2020; 2010) (thousands)'
    ),
    (
        'agricultural_census_report', 'average_agricultural_land',
        'Average agricultural land per holding by type of activity, census (2020; 2010) (ha)'
    ),
    ('agricultural_census_report', 'land_area', 'Land of holdings by land use, census (2020; 2010) (thousand ha)'),
    ('agricultural_census_report', 'sown_area', 'Sown area of holdings by crop, census (2020; 2010) (thousand ha)'),
    ('agricultural_census_report', 'livestock', 'Livestock in holdings, census (2020; 2010) (thousand heads)'),
    (
        'agricultural_census_report', 'livestock_per_100_ha',
        'Livestock per 100 ha of agricultural land, census (2020; 2010) (heads)'
    ),
    (
        'agricultural_census_report', 'fertiliser_use',
        'Mineral and lime fertilisers used, pure component, census (2020; 2010) (thousand tonnes)'
    ),
    (
        'agricultural_census_report', 'fertiliser_use_per_ha',
        'Mineral and lime fertilisers used per 1 ha of agricultural land, census (2020; 2010) (kg)'
    ),
    (
        'agricultural_census_report', 'machines',
        'Tractors and agricultural machines, census (2020; 2010) (thousand pieces)'
    ),
    (
        'agricultural_census_report', 'machines_per_100_holdings',
        'Tractors and agricultural machines per 100 holdings, census (2020; 2010)'
    ),
    (
        'agricultural_census_report', 'households_with_holder',
        'Households with an agricultural holding user by source of income, census (2020; 2010) (thousands)'
    )
)

select
    'gus_psr2020' as source_system,
    t.block_id,
    b.block_name,
    'gus_psr2020:' || t.block_id || ':' || s.unit_code || ':' || s.measure_code as measure_key,
    n.measure_name,
    s.measure_code as measure_codes,
    s.unit_code,
    case s.unit_code
        when 'farms' then 'holdings'
        when 'ha' then 'ha'
        when 'heads' then 'heads'
        when 'ha_per_holding' then 'ha per holding'
        when 'thousand_farms' then 'thousand holdings'
        when 'thousand_ha' then 'thousand ha'
        when 'thousand_heads' then 'thousand heads'
        when 'heads_per_100_ha' then 'heads per 100 ha of agricultural land'
        when 'thousand_tonnes' then 'thousand tonnes'
        when 'kg_per_ha' then 'kg per ha of agricultural land'
        when 'units_per_100_farms' then 'units per 100 holdings'
        when 'thousand_pieces' then 'thousand pieces'
        when 'thousand_households' then 'thousand households'
    end as unit_name,
    s.area_name as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(s.period_year, 1, 1) as date_key,
    cast(s.period_year as varchar) as period_label,
    case
        when s.group_code = '_T' then '{}'
        else cast(to_json(map([t.dimension], [s.group_code])) as varchar)
    end as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    s.group_code = '_T' as is_total,
    s.value,
    case s.cell_status
        when 'low_reliability' then 'low_reliability'
        when 'below_half_unit' then 'flagged'
        else 'ok'
    end as observation_status_key,
    s.source_version,
    s.raw_sha256
from {{ ref('gus_psr2020_tables') }} as s
left join tables as t on s.table_code = t.table_code
left join blocks as b on t.block_id = b.block_id
left join names as n on t.block_id = n.block_id and s.measure_code = n.measure_code
left join geo as g on s.area_name = g.source_code
where s.value is not null
