{{ config(severity='warn') }}
-- Seed nuts_pl (D47): a key or related key that is not an area of dim_geography (a podregion or voivodeship renamed
-- or recoded since the seed was checked), or a current NUTS 3 code whose Eurostat name is not the podregion's name
-- (the name rule the map used before D47, now a cross-check). The map sends a missing key to '_X'.
with seed as (select * from {{ ref('nuts_pl') }}),

geo as (select * from {{ ref('poc_dim_geography') }}),

related as (
    select
        nuts_code,
        unnest(string_split(related_keys, ' ')) as related_key
    from seed
    where related_keys is not null
)

select
    s.nuts_code,
    s.geography_key as key,
    'key not in dim_geography' as problem
from seed as s
left join geo as g on s.geography_key = g.geography_key
where g.geography_key is null
union all
select
    r.nuts_code,
    r.related_key as key,
    'related key not in dim_geography' as problem
from related as r
left join geo as g on r.related_key = g.geography_key
where g.geography_key is null
union all
select
    s.nuts_code,
    s.geography_key as key,
    'name differs from the podregion: ' || g.name_pl as problem
from seed as s
inner join geo as g on s.geography_key = g.geography_key
where
    s.relation = 'current' and s.nuts_level = 3
    and regexp_replace(upper(s.name_en), '^(M\. ST\. |M\. |MIASTO )', '')
    <> regexp_replace(regexp_replace(upper(g.name_pl), '^PODREGION ', ''), '^(M\. ST\. |M\. |MIASTO )', '')
