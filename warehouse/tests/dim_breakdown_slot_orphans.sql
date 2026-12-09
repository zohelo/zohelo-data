-- Gold redesign P3 PR 3 (#3659): a slot code of gold.dim_breakdown with no gold.dim_breakdown_slot row for its
-- dataset and slot (one table's block replacement left the other behind). kpi.py would publish such a combination
-- without that pair, so kpi.orphans() counts the same rows. Fails on any.
with codes as (
    select
        b.breakdown_sk,
        b.dataset_key,
        b.gold_block,
        unnest(range(1, 9)) as slot,
        unnest([b.slot_1_code, b.slot_2_code, b.slot_3_code, b.slot_4_code,
            b.slot_5_code, b.slot_6_code, b.slot_7_code, b.slot_8_code]) as code
    from {{ ref('poc_dim_breakdown') }} as b
)

select
    c.breakdown_sk,
    c.dataset_key,
    c.gold_block,
    c.slot
from codes as c
anti join {{ ref('poc_dim_breakdown_slot') }} as s on c.dataset_key = s.dataset_key and c.slot = s.slot
where c.code is not null
