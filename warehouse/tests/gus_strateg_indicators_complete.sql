-- gus_strateg: the SOR list held 83 indicator dimensions (Dev probe 45746504682, 26 Nov 2026). A list cut short (fewer
-- than 80) or an indicator without the levels and years STRATEG gives for it fails here instead of thinning Gold
-- silently. One test per Silver model (it reads only this model).
-- No rows at all is not a short list: it is the source before its first production load (bronze.load creates the
-- Bronze table empty, and the Bronze loader rejects a file whose SOR list is empty, so a loaded copy always gives
-- rows). Failing on it made every shared build red until STRATEG first answered (builds 46249180813, 46256606880,
-- 29 Nov 2026; Dev probe 46403609876: Bronze and Silver 0 rows).
select
    'indicator dimensions in the SOR list' as problem,
    count(*) as found
from {{ ref('gus_strateg_indicators') }}
having count(*) between 1 and 79
union all
select
    'no levels or years: ' || indicator_id || '.' || dimension_id as problem,
    1 as found
from {{ ref('gus_strateg_indicators') }}
where territory_levels_json is null or years_json is null
