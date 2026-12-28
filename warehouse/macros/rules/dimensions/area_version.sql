{# Rules of the table gold.dim_geography_version (DIM-002): the copy of the table before a build and the refusal of
   two versions of one area that overlap. #}
{% macro keep_area_version_before() %}
    {% if execute and adapter.get_relation(database=this.database, schema=this.schema, identifier=this.identifier) is not none %}
create or replace temp table area_version_before as select * from {{ this }};
{% else %}
        
create or replace temp table area_version_before as
select
    cast(null as varchar) as area_key,
    cast(null as varchar) as geography_key,
    cast(null as varchar) as name,
    cast(null as varchar) as level_name,
    cast(null as varchar) as teryt_unit_type,
    cast(null as date) as valid_from,
    cast(null as date) as valid_to,
    cast(null as varchar) as start_basis,
    cast(null as boolean) as is_current,
    cast(null as boolean) as is_special,
    cast(null as boolean) as is_inferred
limit 0;

    {% endif %}
{% endmacro %}

{% macro before_replace__area_version(relation, copy) %}
    {% if relation == 'gold.dim_geography_version' %}
with rows_of_area as (
    select
        area_key,
        valid_from,
        valid_to,
        row_number() over (order by area_key, valid_from) as n
    from {{ copy }}
)
select a.area_key || ' overlaps' as reason
from rows_of_area as a
join rows_of_area as b
    on a.area_key = b.area_key
    and a.n <> b.n
    and a.valid_from <= coalesce(b.valid_to, date '9999-12-31')
    and b.valid_from <= coalesce(a.valid_to, date '9999-12-31')
group by a.area_key
order by a.area_key
{% else %}
select cast(null as varchar) as reason limit 0
{% endif %}
{% endmacro %}
