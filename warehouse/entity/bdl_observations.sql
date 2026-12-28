-- Silver: GUS BDL observations of one subgroup, typed. Applied by the loader to ONE Bronze file
-- (all parts of the subgroup's newest complete download); `bronze` is that file, `variables` the
-- subgroup's rows of silver.bdl_variables. The result replaces the subgroup's partition in
-- silver.bdl_observations (design #875).
-- One row per unit (unit_code + unit_name) x dimension_values x year. The unit needs its name:
-- the website export gives the Górnośląsko-Zagłębiowska Metropolia the code of ŚLĄSKIE
-- (012400000000; probe 20 Oct, P1314/P1410). Parts of one download can overlap (their territory
-- selections share units); the rule, from the 20 Oct probe (#868, #875):
--   identical rows collapse; an empty value gives way to a published one;
--   two different published values for one key are a conflict: value_conflicts counts them
--   and the loader rejects the subgroup (listed for the owner, never silently collapsed).
-- value_code: the common code of warehouse/clean_rules/value_codes.csv for the sign of GUS (null = normal
-- value); value is null for the codes missing, secret and not_applicable when the publisher wrote nothing or 0.
-- The loader makes the table: a column here stands in SILVER_COLUMNS of ingestion/to_bronze/gus_bdl/entities.py, same order.
with typed as (
    select
        b.*,
        nullif(trim(b.value_text), '') as published,
        try_cast(b.year as integer) as year_int,
        try_cast(replace(nullif(trim(b.value_text), ''), ',', '.') as double) as number_value
    from bronze as b
),

codes as (
    select
        source_system,
        publisher_code,
        nullif(code, '') as value_code
    from read_csv('warehouse/clean_rules/value_codes.csv', all_varchar = true)
),

ranked as (
    select
        *,
        count(distinct published) over (partition by unit_code, unit_name, dimension_values, year_int)
            as published_values,
        row_number() over (
            partition by unit_code, unit_name, dimension_values, year_int
            order by published is null, part_index, source_row_number
        ) as pick
    from typed
)

select
    r.subgroup_id,
    v.variable_id,
    r.unit_code,
    case length(r.unit_code) when 12 then 'BDL' when 7 then 'TERC' end as unit_code_scheme,
    r.unit_name,
    r.year_int as year,
    case
        when c.value_code in ('missing', 'secret', 'not_applicable') and coalesce(r.number_value, 0) = 0
            then null
        else r.number_value
    end as value,
    r.value_text,
    r.measure_unit,
    r.attribute,
    r.dimension_values,
    r.channel,
    r.source_version,
    r.raw_sha256,
    r.published_values > 1 as value_conflict,
    c.value_code
from ranked as r
left join variables as v
    on r.dimension_values = v.dimension_key
left join codes as c
    on c.source_system = 'gus_bdl' and r.attribute = c.publisher_code
where r.pick = 1
