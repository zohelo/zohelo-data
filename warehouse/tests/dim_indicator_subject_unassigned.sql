{# Gold redesign P4 (#3665 choice 1): per source, the activated measures of gold.dim_indicator without a subject area
   ('_U': no row in warehouse/seed_rows/indicator_subject/<source_system>.csv matches them), with their share. Such a
   measure stays out of every subject fact; the build warns and lists the sources, it does not fail. #}
{{ config(severity='warn') }}
select
    source_system,
    count(*) as measures,
    count(*) filter (where subject_area = '_U') as unassigned_measures,
    round(count(*) filter (where subject_area = '_U') / count(*), 3) as unassigned_share
from {{ ref('poc_dim_indicator') }}
where not is_special
group by source_system
having count(*) filter (where subject_area = '_U') > 0
