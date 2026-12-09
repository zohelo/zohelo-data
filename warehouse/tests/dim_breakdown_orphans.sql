-- Gold redesign P3 PR 3 (#3659): every combination of gold.dim_breakdown is the breakdown of a series of
-- gold.dim_series (both are rebuilt per Gold block from the same build stages; the other direction is the
-- relationships test on dim_series.breakdown_sk). A row here is a combination left behind by one table's block
-- replacement. Fails on any.
select
    b.breakdown_sk,
    b.dataset_key,
    b.gold_block
from {{ ref('poc_dim_breakdown') }} as b
anti join {{ ref('poc_dim_series') }} as s on b.breakdown_sk = s.breakdown_sk
