{{ config(severity='warn') }}
-- A Polish NUTS code of Eurostat's GEO code list that seed nuts_pl (D47) does not list: the map leaves it unmatched
-- ('_X', code kept). Eurostat added a code (a new NUTS version), so the seed needs a row. PLR (Southern polar
-- regions) is an aggregate that only begins like Poland (poc_dim_geography).
select c.code
from {{ ref('eurostat_codes') }} as c
left join {{ ref('nuts_pl') }} as n on c.code = n.nuts_code
where c.codelist_id = 'GEO' and regexp_matches(c.code, '^PL[0-9A-Z]{1,3}$') and c.code <> 'PLR' and n.nuts_code is null
group by c.code
