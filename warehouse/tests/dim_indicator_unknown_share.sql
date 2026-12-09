{# Gold redesign P2 (#3633 item 8): per source, the activated measures of gold.dim_indicator whose additivity is
   unknown (no declaration in warehouse/seed_rows/indicator_additivity/ and no rate unit), with their share. The rest
   is declared per source in P4; until then the build warns and lists the sources, it does not fail. #}
{{ config(severity='warn') }}
select
    source_system,
    count(*) as measures,
    count(*) filter (where additivity = 'unknown') as unknown_measures,
    round(count(*) filter (where additivity = 'unknown') / count(*), 3) as unknown_share
from {{ ref('poc_dim_indicator') }}
where not is_special
group by source_system
having count(*) filter (where additivity = 'unknown') > 0
