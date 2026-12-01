{{ config(severity='warn') }}
-- A row of seed dbw_area (D46) whose area is no longer a current powiat of dim_geography, or whose name is not
-- the name the map generates for that powiat: TERYT changed (1 January), so the row needs a new check. A row that
-- keeps a position unmatched on purpose ('_X', a unit that no longer exists) is not checked.
select
    a.position_id,
    a.name,
    a.geography_key
from {{ ref('dbw_area') }} as a
left join {{ ref('poc_dim_geography') }} as g on a.geography_key = g.geography_key and g.level_name = 'powiat'
where a.geography_key <> '_X' and (g.geography_key is null or upper(trim(a.name)) <> 'POWIAT ' || upper(g.name_pl))
