-- Gold redesign P2 (#3633 item 7): gold.dim_indicator holds every activated measure of gold.dim_measure once, plus
-- the special members '_Z' and '_U': its row count is the activated rows plus 2. A row returned: the counts differ
-- (a measure missing or repeated, or a special member missing).
with counts as (
    select
        (select count(*) from {{ ref('poc_dim_measure') }} where activated) as activated_measures,
        (select count(*) from {{ ref('poc_dim_indicator') }}) as indicator_rows,
        (select count(*) from {{ ref('poc_dim_indicator') }} where is_special) as special_rows
)

select *
from counts
where indicator_rows != activated_measures + 2 or special_rows != 2
