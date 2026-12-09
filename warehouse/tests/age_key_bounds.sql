-- Seed age (Gold redesign P3, #3649): the key of an age class is derived from its bounds, so key and bounds agree.
-- [age_from, age_to) is half-open in age_unit (Y, M or D); age_to null = open-ended. Key: <unit>_GE<from> when
-- open-ended, <unit>_LT<to> from 0, <unit><from> for one unit, else <unit><from>T<to - 1> (CL_AGE style: Y15T64 is
-- 15 to 64 years). The special members _T, _Z, _U and _X have no bounds and no unit. A row here is a key that
-- does not follow from its bounds, a class with bounds out of order, or a special member with bounds.
with classes as (
    select
        age_key,
        age_unit,
        age_from,
        age_to,
        age_key in ('_T', '_Z', '_U', '_X') as is_special,
        case
            when age_to is null then age_unit || '_GE' || cast(age_from as varchar)
            when age_from = 0 then age_unit || '_LT' || cast(age_to as varchar)
            when age_to = age_from + 1 then age_unit || cast(age_from as varchar)
            else age_unit || cast(age_from as varchar) || 'T' || cast(age_to - 1 as varchar)
        end as derived_key
    from {{ ref('age') }}
)

select *
from classes
where
    case
        when is_special then age_unit is not null or age_from is not null or age_to is not null
        else
            age_unit is null
            or age_unit not in ('Y', 'M', 'D')
            or age_from is null
            or age_from < 0
            or age_to <= age_from
            or derived_key is distinct from age_key
    end
