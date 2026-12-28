{{ config(alias='dim_spending_purpose', list_file='dimension_lists/spending_purpose.csv') }}
{# Purpose of spending: one row per code of a version of the list warehouse/dimension_lists/spending_purpose.csv,
   which comes from the official source, and the four special members (_T, _Z, _U, _X). A code of a publisher that is
   not in the list belongs to _X. A code whose upper code is not in the same version of the list stops the build
   before the table is replaced. #}
with list as (
    select
        code,
        version,
        parent_code,
        cast(level as integer) as level,
        name_pl,
        name_en,
        cast(valid_from as date) as valid_from,
        cast(valid_to as date) as valid_to
    from {{ list_file() }}
),

lost as (
    select string_agg(part.version || ':' || part.code, ', ' order by part.version || ':' || part.code) as codes
    from list as part
    left join list as upper on part.version = upper.version and part.parent_code = upper.code
    where part.parent_code is not null and upper.code is null
),

members as (
    select
        version || ':' || code as spending_purpose_key,
        code,
        version,
        version || ':' || parent_code as parent_key,
        level,
        name_pl,
        name_en,
        valid_from,
        valid_to,
        false as is_special
    from list
    union all
    select
        sign as spending_purpose_key,
        null as code,
        null as version,
        null as parent_key,
        -1 as level,
        name_pl,
        name_en,
        null as valid_from,
        null as valid_to,
        true as is_special
    from (
        values
        ('_T', 'Razem', 'Total'),
        ('_Z', 'Nie dotyczy', 'Not applicable'),
        ('_U', 'Nieznane', 'Unknown'),
        ('_X', 'Niedopasowane', 'Not matched')
    ) as special (sign, name_pl, name_en)
)

select
    {{ poc_sk('spending_purpose', ['members.spending_purpose_key']) }} as spending_purpose_sk,
    members.spending_purpose_key,
    members.code,
    members.version,
    members.parent_key,
    members.level,
    members.name_pl,
    members.name_en,
    members.valid_from,
    members.valid_to,
    members.is_special,
    false as is_inferred
from members
cross join lost
where case when lost.codes is null then true else error('no upper code: ' || lost.codes) end
