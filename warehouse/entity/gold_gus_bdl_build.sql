-- Gold build stage of ONE GUS BDL subgroup, by rule (docs/gold-coverage.md): every row of the subgroup's
-- Silver file with a value, every year and every territorial level, in the common observation shape (the
-- 21 columns of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to one Silver file,
-- after the steps that make the tables `signs` (gold_gus_bdl_signs.sql: the no-value signs), `labels`
-- (gold_gus_bdl_labels.sql: period, measure and total rules), `units` (gold_gus_bdl_units.sql: the area
-- of each unit) and `cells` (gold_gus_bdl_cells.sql: cells an area gets from a second unit). Relations:
--   silver    the subgroup's file of silver.bdl_observations
--   names     gold.coverage rows of GUS BDL (block_id, block_name)
-- Every row is shaped on its own with these lookups: nothing is grouped or ranked by series here.
--   measure_key = gus_bdl:<subgroup>:<measure unit>[:<measure labels>][:YTD]@<frequency>; YTD is a
--                 cumulative period from January (D45; `labels`), its own measure beside the plain one
--   date_key    = 1 January of the year, or the first day of the month, quarter or half-year the first label
--                 names (for a year to date: the closing month or quarter)
--   unit        = the measure unit as published (D33); nothing is converted
--   no value    = a 0 under a no-value sign (`signs`) is not a value and is not loaded (#2852); a number
--                 other than 0 under such a sign is kept
--   geography   = the unit's area (`units`); a cell the area already has from another of its units
--                 (`cells`) stays under `_X` and the unit's own code `<code>#<area>`
--   status      = `forecast` for a year after the year of the subgroup's version (a value for a year
--                 that had not ended when GUS published it is not an observation) and for every row of a
--                 subgroup named a projection ("prognoza"); else `ok`
with block_names as (
    select
        block_id,
        any_value(block_name) as block_name
    from names
    group by block_id
)

select
    'gus_bdl' as source_system,
    s.subgroup_id as block_id,
    coalesce(n.block_name, s.subgroup_id) as block_name,
    'gus_bdl:'
    || s.subgroup_id
    || ':'
    || coalesce(s.measure_unit, '-')
    || coalesce(':' || nullif(l.measure_label, ''), '')
    || coalesce(':' || l.period_kind, '')
    || '@'
    || l.frequency as measure_key,
    coalesce(n.block_name, s.subgroup_id)
    || coalesce(' — ' || nullif(l.measure_label, ''), '')
    || ' — '
    || coalesce(s.measure_unit, '-')
    || case when l.period_kind = 'YTD' then ' — year to date' else '' end
    || ' ['
    || l.frequency
    || ']' as measure_name,
    case
        when l.period_kind is null then l.measure_label
        else concat_ws(':', nullif(l.measure_label, ''), l.period_kind)
    end as measure_codes,
    coalesce(s.measure_unit, '-') as unit_code,
    coalesce(s.measure_unit, '-') as unit_name,
    case when c.unit_code is null then u.geography_source_code else u.twin_code end as geography_source_code,
    case when c.unit_code is null then u.geography_key else '_X' end as geography_key,
    l.frequency,
    make_date(s.year, l.start_month, 1) as date_key,
    coalesce(l.period_code || ' ', '') || s.year as period_label,
    l.breakdown_json,
    -- the breakdown values are the labels themselves: the same text names them (slot_<n>_label of
    -- gold.gus_bdl_breakdown, Gold redesign P3, #3649)
    l.breakdown_json as breakdown_label_json,
    l.sex_code,
    l.is_total,
    s.value,
    case
        when s.value_conflict then 'conflicting_values'
        when lower(n.block_name) like '%prognoz%' then 'forecast'
        when
            substr(s.source_version, 1, 4) <> '1970'
            and s.year > try_cast(substr(s.source_version, 1, 4) as integer)
            then 'forecast'
        else 'ok'
    end as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
left join labels as l on s.dimension_values is not distinct from l.dimension_values
left join units as u on s.unit_code = u.unit_code and s.unit_name is not distinct from u.unit_name
left join signs as z on s.channel = z.channel and lower(s.attribute) = z.sign
left join cells as c
    on
        s.unit_code = c.unit_code
        and s.unit_name is not distinct from c.unit_name
        and s.dimension_values is not distinct from c.dimension_values
        and s.year = c.year
left join block_names as n on s.subgroup_id = n.block_id
where
    s.value is not null
    and coalesce(l.frequency, '') <> 'X'
    and not (s.value = 0 and z.sign is not null)
