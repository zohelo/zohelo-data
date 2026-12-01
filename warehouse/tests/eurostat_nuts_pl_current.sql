-- Seed nuts_pl (D47): a current code must keep the area the shared lists give it, and every podregion has exactly one
-- current NUTS 3 code. Fails on a current NUTS 1 or NUTS 2 code whose key differs from poc_nuts_pl() (a voivodeship,
-- or the NUTS area itself), a current NUTS 3 code that is not a podregion key, and a podregion key held by more than
-- one current code (two codes on one key would put two series on one series_key and reject the block).
with seed as (select * from {{ ref('nuts_pl') }}),

shared as ({{ poc_nuts_pl() }}),

expected as (
    select
        nuts_code,
        case when level_name = 'wojewodztwo' then 'TERC:' || woj_code else 'NUTS:' || nuts_code end as geography_key
    from shared
)

select
    s.nuts_code,
    s.geography_key,
    'differs from poc_nuts_pl()' as problem
from seed as s
inner join expected as e on s.nuts_code = e.nuts_code
where s.relation <> 'current' or s.geography_key <> e.geography_key
union all
select
    s.nuts_code,
    s.geography_key,
    'current NUTS 1 or 2 code missing from poc_nuts_pl()' as problem
from seed as s
left join expected as e on s.nuts_code = e.nuts_code
where s.relation = 'current' and s.nuts_level < 3 and e.nuts_code is null
union all
select
    s.nuts_code,
    s.geography_key,
    'current NUTS 3 code not keyed to a podregion' as problem
from seed as s
where s.relation = 'current' and s.nuts_level = 3 and s.geography_key not like 'BDL:%'
union all
select
    min(s.nuts_code) as nuts_code,
    s.geography_key,
    'podregion with more than one current code' as problem
from seed as s
where s.relation = 'current' and s.nuts_level = 3
group by s.geography_key
having count(*) > 1
