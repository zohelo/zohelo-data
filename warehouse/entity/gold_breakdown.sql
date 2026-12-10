-- Gold source combination dimension of ONE block (Gold redesign P3, #3649; docs/model.md "Source-specific
-- dimensions on subject facts", rule 2): one row per distinct breakdown of each dataset of the block (the block, or
-- the finer part of it the source declares; `combinations`: gold_breakdown_combinations.sql), keyed by breakdown_sk,
-- with the codes of its slots in the dataset's own dimension order (gold.<source>_breakdown_slot names each slot's dimension), the conformed sex and age keys mapped
-- so far (`_Z` no such slot, `_T` the source's total, `_X` a code without an exact map row) and the total flag.
-- slot_<n>_label only where the build stage gives labels (breakdown_label_json: GUS BDL, whose codes are its labels,
-- and the sources that name their codes); Eurostat and GUS DBW names are in gold.<source>_breakdown_member. A dataset
-- without breakdowns has one row, the "none" combination (no slot). Never unioned across blocks: readers filter
-- block_id (and dataset_key, whose slots gold.<source>_breakdown_slot names). Rows ordered by dataset, then the slot
-- codes.
select
    breakdown_sk,
    source_system,
    dataset_key,
    block_id,
    list_filter(pairs, lambda p: p.slot = 1)[1].code as slot_1_code,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 1)[1].label as slot_1_label,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 2)[1].code as slot_2_code,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 2)[1].label as slot_2_label,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 3)[1].code as slot_3_code,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 3)[1].label as slot_3_label,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 4)[1].code as slot_4_code,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 4)[1].label as slot_4_label,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 5)[1].code as slot_5_code,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 5)[1].label as slot_5_label,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 6)[1].code as slot_6_code,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 6)[1].label as slot_6_label,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 7)[1].code as slot_7_code,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 7)[1].label as slot_7_label,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 8)[1].code as slot_8_code,  -- noqa: RF02
    list_filter(pairs, lambda p: p.slot = 8)[1].label as slot_8_label,  -- noqa: RF02
    sex_key,
    cast(cast(cast('0x' || substr(md5('sex|' || sex_key), 1, 16) as ubigint) as bit) as bigint) as sex_sk,
    age_key,
    cast(cast(cast('0x' || substr(md5('age|' || age_key), 1, 16) as ubigint) as bit) as bigint) as age_sk,
    is_total
from combinations
order by
    dataset_key,
    slot_1_code, slot_2_code, slot_3_code, slot_4_code, slot_5_code, slot_6_code, slot_7_code, slot_8_code
