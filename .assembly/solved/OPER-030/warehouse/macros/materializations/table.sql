{# The `table` materialization of dbt-duckdb, with two changes.
   A table is first made as a copy in the memory of DuckDB (what does not fit goes to its temporary folder); the rules
   before_replace__… (macros/rules/operations/before_replace.sql) are asked about the copy, and only when none has a
   reason the rows go to the store.
   The R2 Data Catalog bills every request: a table whose columns did not change is replaced in place (delete all and
   insert, one commit, about 4 requests) instead of being built under a temporary name, renamed twice and dropped
   (about 18). Deletes are copy-on-write, so the old files leave the table whole and no delete files pile up; a table
   without that property, or with other columns, is rebuilt under a temporary name, and gets the property. #}
{% materialization table, adapter="duckdb", supported_languages=['sql', 'python'] %}
  {%- set language = model['language'] -%}
  {%- set existing = load_cached_relation(this) -%}
  {%- set target_relation = this.incorporate(type='table') -%}
  {%- set copy = local_copy_of(this) -%}
  {{ run_hooks(pre_hooks, inside_transaction=False) }}
  {{ run_hooks(pre_hooks, inside_transaction=True) }}

  {{ drop_relation_if_exists(copy) }}
  {% call statement('make_copy', language=language) -%}
    {%- if language == 'python' -%}
      {{- create_table_as(False, copy, compiled_code, language) }}
    {%- else -%}
      create table {{ copy }} as ({{ compiled_code }}
      );
    {%- endif -%}
  {%- endcall %}
  {% do before_replace(target_relation, copy) %}

  {# a Python model is never replaced in place #}
  {% if existing is not none and existing.is_table and language == 'sql' and same_shape_for_replace(existing, copy) %}
    {% call statement('main', auto_begin=False) -%}
      begin transaction;
      delete from {{ existing }};
      insert into {{ existing }}
      select * from {{ copy }};
      commit;
    {%- endcall %}
  {% else %}
    {%- set intermediate = make_intermediate_relation(target_relation) -%}
    {%- set backup = make_backup_relation(target_relation, 'table' if existing is none else existing.type) -%}
    {{ drop_relation_if_exists(load_cached_relation(intermediate)) }}
    {{ drop_relation_if_exists(load_cached_relation(backup)) }}
    {% call statement('main') -%}
      create table {{ intermediate }}
      with ('write.delete.mode' = 'copy-on-write', 'write.update.mode' = 'copy-on-write')
      as (select * from {{ copy }});
    {%- endcall %}
    {% if existing is not none %}
      {{ adapter.rename_relation(existing, backup) }}
    {% endif %}
    {{ adapter.rename_relation(intermediate, target_relation) }}
    {{ adapter.commit() }}
    {{ drop_relation_if_exists(backup) }}
  {% endif %}
  {{ drop_relation_if_exists(copy) }}

  {{ run_hooks(post_hooks, inside_transaction=True) }}
  {% do persist_docs(target_relation, model) %}
  {{ adapter.commit() }}
  {{ run_hooks(post_hooks, inside_transaction=False) }}
  {{ return({'relations': [target_relation]}) }}
{% endmaterialization %}

{# Whether the new rows fit the table as it is: the same columns, in order, with the same types, and deletes that
   rewrite files (copy-on-write). #}
{% macro same_shape_for_replace(relation, copy) %}
  {%- if not execute -%}{{ return(false) }}{%- endif -%}
  {%- set mode = run_query("select value from iceberg_table_properties(" ~ relation ~ ") where key = 'write.delete.mode'") -%}
  {%- if mode.rows | length == 0 or mode.rows[0][0] != 'copy-on-write' -%}{{ return(false) }}{%- endif -%}
  {%- set old = [] -%}
  {%- for row in run_query("describe " ~ relation).rows -%}{%- do old.append([row[0], row[1]]) -%}{%- endfor -%}
  {%- set new = [] -%}
  {%- for row in run_query("describe " ~ copy).rows -%}{%- do new.append([row[0], row[1]]) -%}{%- endfor -%}
  {{ return(old == new) }}
{% endmacro %}

{# The place of the new rows of a table until its rules were asked: a table in the memory of DuckDB. #}
{% macro local_copy_of(relation) %}
  {{ return(api.Relation.create(
      database='memory', schema='main', identifier=relation.schema ~ '__' ~ relation.identifier ~ '__copy', type='table'
  )) }}
{% endmacro %}
