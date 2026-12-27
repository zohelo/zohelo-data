{#
  Incremental materialization for DuckDB.

  Includes a call to before_replace before the data is merged.
#}
{% macro get_incremental_strategy(strategy) %}
  {%- set macro = adapter.dispatch('get_incremental_strategy', 'dbt_duckdb')(strategy) -%}
  {{ return(macro) }}
{% endmacro %}

{% materialization incremental, adapter='duckdb' %}
  {%- set target_relation = this -%}
  {%- set existing_relation = load_relation(target_relation) -%}
  {%- set tmp_relation = make_temp_relation(target_relation) -%}

  {%- call statement('create_tmp', fetch_result=False) -%}
    create temporary table {{ tmp_relation }} as {{ sql }}
  {%- endcall -%}

  {{ before_replace(target_relation, tmp_relation) }}

  {%- if existing_relation is none -%}
    create table {{ target_relation }} as select * from {{ tmp_relation }}
  {%- else -%}
    {%- set strategy = config.get('incremental_strategy', default='append') -%}
    {{ get_incremental_strategy(strategy)(target_relation, tmp_relation) }}
  {%- endif -%}
{% endmaterialization %}
