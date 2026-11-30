-- World Bank IDS (#2813): ids_series takes every series code the observations use (#2799), so the relationships test
-- from ids_observations to it cannot fail any more. This catches what it used to: a series-code normalisation bug.
-- The series member describes all but one observed code (DT.TDS.DECT.GN.ZS in the 7 Nov 2026 archive), so more than 5
-- observed-only codes, or an observed-only code that equals a described one apart from case and spaces, fails.
with observed_only as (
    select series_code from {{ ref('ids_series') }} where not in_series_metadata
),

described as (
    select series_code from {{ ref('ids_series') }} where in_series_metadata
)

select
    'observed-only series codes' as problem,
    cast(count(*) as varchar) as detail
from observed_only
having count(*) > 5
union all
select
    'observed-only code matches a described code' as problem,
    o.series_code || ' ~ ' || d.series_code as detail
from observed_only as o
inner join described as d
    on upper(trim(o.series_code)) = upper(trim(d.series_code))
