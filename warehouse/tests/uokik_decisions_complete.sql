-- uokik_decisions (PLG-020, PLG-021): every category in Silver holds exactly the decisions the view states for it
-- (@descendants of a category counts its documents only; equal for all 12 categories of the export of 30 Nov 2026),
-- and Silver is not empty. A changed export or cell layout that loses decisions fails here instead of thinning the
-- counts silently. One test per Silver model (it reads no other model).
with categories as (
    select
        category_key,
        count(*) as decisions,
        max(category_descendants) as stated,
        count(distinct category_descendants) as statements
    from {{ ref('uokik_decisions') }}
    group by category_key
)

select
    category_key,
    decisions || ' decisions, ' || stated || ' stated' as problem
from categories
where decisions <> stated or statements > 1 or stated is null
union all
select
    'all' as category_key,
    'no decisions' as problem
from (select count(*) as n from {{ ref('uokik_decisions') }}) as t
where t.n = 0
