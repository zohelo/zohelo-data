-- Gold build stage of the GUS PSR 2020 part 1 characteristics matrices, by rule (docs/gold-coverage.md; #2922): every
-- value of silver.gus_psr2020_matrix (TABL. 3 to 9, 11 and 12 of "Charakterystyka gospodarstw rolnych w 2020 r.",
-- Poland, census 2020) in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by
-- warehouse/observations.py to the table's files as one block. Relations:
--   silver      the data files of silver.gus_psr2020_matrix (table x scope x unit x item path x column group)
--   measure_key = gus_psr2020:gus_psr2020_matrix:<unit>:<table>:<item path>@A: the table and Silver's item path (the
--                 headings and the label, identified by text, never by row position) are the measure; the census
--                 year is the period, so A is the only frequency
--   unit        = as the table prints it (the unit line above the item; docs/sources/gus_psr2020.md)
--   value       = as published (D33; nothing rescaled)
--   breakdown   = the column's breakdown (Silver group_code 'dimension=code[,dimension=code]': area_group, activity,
--                 income_source, production, sex and age_group, economic_size, farm_type) plus
--                 {"holding_group": "private_farms"} for the private-farms printing; the table's total column of all
--                 holdings is {} (is_total); TABL. 7 covers private farms only, so its total column is its total
--                 series; TABL. 8 (private farms only) has no total column. Labels: the column's header path as
--                 printed, 'W tym gospodarstwa indywidualne'.
--   sex_code    = TABL. 9 (by sex and age of the manager): M or F from the column's sex, T for its total and its
--                 age-only columns (both sexes); null in the other tables (no sex breakdown)
--   date_key    = 2020-01-01 (census year), period_label 2020
--   geography   = Poland (PL): national tables
--   status      = ok; a stored 0 (more than zero, less than half a unit) is `flagged`
-- Not loaded: cells without a value (GUS symbols '.', '#', 'x'; an empty cell is no Silver row; nothing is 0-filled)
-- and the rows Silver marks ambiguous (an item path printed on two rows of one table, scope and unit).
-- The curated stage poc_build_gus_psr2020 (gus_psr2020_tables) stays the KPI layer.
with obs as (
    select
        s.*,
        'gus_psr2020:gus_psr2020_matrix:' || s.unit_code || ':' || s.table_code || ':' || s.item_path || '@A'
            as measure_key,
        list_transform(
            list_filter(string_split(s.group_code, ','), lambda x: contains(x, '=')),
            lambda x: string_split(x, '=')
        ) as pairs
    from silver as s
    where s.value is not null and not s.ambiguous
),

named as (
    select
        o.*,
        -- the English path of the first printing (all holdings before private farms, then by row): one name per key
        first(coalesce(o.item_path_en, o.item_path) order by o.scope_code, o.sheet_name, o.row_number) over (
            partition by o.measure_key
        ) as name_en,
        map(
            list_transform(o.pairs, lambda x: x[1])
            || case when o.scope_code = 'private_farms' then ['holding_group'] else [] end,
            list_transform(o.pairs, lambda x: x[2])
            || case when o.scope_code = 'private_farms' then ['private_farms'] else [] end
        ) as breakdown
    from obs as o
)

select
    'gus_psr2020' as source_system,
    'gus_psr2020_matrix' as block_id,
    'GUS PSR 2020 agricultural census: characteristics of holdings (part 1, TABL. 3 to 12)' as block_name,
    n.measure_key,
    n.name_en
    || ' (PSR 2020, TABL. '
    || ltrim(replace(n.table_code, 'tabl_', ''), '0')
    || ', '
    || case n.unit_code
        when 'number' then 'number'
        when 'ha' then 'ha'
        when 'heads' then 'heads'
        when 'pieces' then 'pieces'
        when 'lsu' then 'livestock units'
        when 'kg_per_ha' then 'kg per ha'
        when 'thousand_awu' then 'thousand AWU'
        when 'thousand_persons' then 'thousand persons'
        when 'thousand_eur' then 'thousand euro'
        else n.unit_code
    end
    || ')' as measure_name,
    n.table_code as measure_codes,
    n.unit_code,
    case n.unit_code
        when 'number' then 'w liczbach bezwzględnych (number)'
        when 'ha' then 'w hektarach (ha)'
        when 'heads' then 'w sztukach (heads)'
        when 'pieces' then 'w sztukach (pieces)'
        when 'lsu' then 'w sztukach dużych (livestock units)'
        when 'kg_per_ha' then 'w kilogramach na 1 ha (kg per ha)'
        when 'thousand_awu' then 'w tysiącach AWU (thousand annual work units)'
        when 'thousand_persons' then 'w tysiącach osób (thousand persons)'
        when 'thousand_eur' then 'w tysiącach euro (thousand euro)'
        else n.unit_code
    end as unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    'A' as frequency,
    make_date(n.period_year, 1, 1) as date_key,
    cast(n.period_year as varchar) as period_label,
    cast(to_json(n.breakdown) as varchar) as breakdown_json,
    -- each column dimension labelled with the column's header path as printed, the private farms with the sheet title
    cast(to_json(map(
        list_transform(n.pairs, lambda x: x[1])
        || case when n.scope_code = 'private_farms' then ['holding_group'] else [] end,
        list_transform(n.pairs, lambda x: n.header_path)
        || case when n.scope_code = 'private_farms' then ['W tym gospodarstwa indywidualne'] else [] end
    )) as varchar) as breakdown_label_json,
    case
        when n.breakdown['sex'] in ('M', 'F') then n.breakdown['sex']
        when n.table_code = 'tabl_09' then 'T'
    end as sex_code,
    n.group_code = '_T' and (n.scope_code = 'all' or n.table_code = 'tabl_07') as is_total,
    cast(n.value as double) as value,
    case n.cell_status when 'below_half_unit' then 'flagged' else 'ok' end as observation_status_key,
    n.source_version,
    n.raw_sha256
from named as n
