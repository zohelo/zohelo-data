{# Refuses new rows of gold.dim_geography_version when two versions of one area share a day. #}
{% macro before_replace__area_version(relation, copy) %}
{% if relation.identifier != 'dim_geography_version' %}
select cast(null as varchar) as reason where false
{% else %}
with numbered as (
    select
        area_key,
        valid_from,
        valid_to,
        row_number() over (partition by area_key order by valid_from) as rn
    from {{ copy }}
)

select a.area_key || ' overlaps' as reason
from numbered as a
join numbered as b
    on a.area_key = b.area_key
    and a.rn < b.rn
    and b.valid_from <= coalesce(a.valid_to, date '9999-12-31')
group by a.area_key
order by a.area_key
{% endif %}
{% endmacro %}
