-- Seed nuts_pl (D47): an older code is never put on a current area. Every row that is not current keeps its own key
-- 'NUTS:<code>', so a dataset that holds an old and a new code for the same territory keeps two series, as published.
select
    nuts_code,
    geography_key,
    relation
from {{ ref('nuts_pl') }}
where
    (relation <> 'current' and geography_key <> 'NUTS:' || nuts_code)
    or (relation = 'current' and related_keys is not null)
    or (relation in ('same_area', 'within', 'union') and related_keys is null)
    or substr(nuts_code, 1, 2) <> 'PL'
    or length(nuts_code) <> nuts_level + 2
