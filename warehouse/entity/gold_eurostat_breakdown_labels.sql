-- Names of one Eurostat dataset's breakdown codes for gold_breakdown_member.sql (Gold redesign P3, #3649): the English
-- name of each code of the code list that enumerates the dimension in this dataset (silver.eurostat_dimensions and
-- eurostat_codes, the lookups `dims` and `codes`). Eurostat structures give no dimension names, so there is no
-- `dimension` row. Relations: combinations (gold_breakdown_combinations.sql, for the block id), dims, codes.
with dimension_lists as (
    select
        dimension_id,
        any_value(codelist_id) as codelist_id
    from dims
    where upper(dataset_id) in (select distinct c.block_id from combinations as c)
    group by dimension_id
),

code_names as (
    select
        codelist_id,
        code,
        any_value(name_en) as name_en
    from codes
    group by codelist_id, code
)

select
    'code' as kind,
    l.dimension_id,
    n.code,
    n.name_en as label
from dimension_lists as l
inner join code_names as n on l.codelist_id = n.codelist_id
