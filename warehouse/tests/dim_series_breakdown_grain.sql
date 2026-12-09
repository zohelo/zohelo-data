-- Gold redesign P3 PR 3 (#3659; docs/model.md "Source-specific dimensions on subject facts", rule 1): dim_series has
-- one row per measure × geography (with the source code of an unmatched area, as in series_key) × breakdown_sk, the
-- grain series_key has, checked the other way. A duplicate means two breakdown texts of one dataset that give one
-- breakdown_sk (the combination key coarser than series_key). Fails on any.
select
    measure_key,
    geography_key,
    case when geography_key = '_X' then coalesce(geography_source_code, '') end as geography_source_code,
    breakdown_sk,
    list(series_key order by series_key) as series_keys
from {{ ref('poc_dim_series') }}
group by
    measure_key,
    geography_key,
    case when geography_key = '_X' then coalesce(geography_source_code, '') end,
    breakdown_sk
having count(*) > 1
