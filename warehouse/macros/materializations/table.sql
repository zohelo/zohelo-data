{# The `table` materialization of dbt-duckdb, with one change for the R2 Data Catalog, which bills every request:
   a table whose columns did not change is replaced in place (delete all and insert, one commit, about 4 requests)
   instead of being built under a temporary name, renamed twice and dropped (about 18). Deletes are copy-on-write,
   so the old files leave the table whole and no delete files pile up; a table without that property, or with other
   columns, is rebuilt under a temporary name as before, and gets the property. #}
{% materialization table, adapter="duckdb", supported_languages=['sql', 'python'] %}
  {%- set language = model['language'] -%}
  {%- set existing = load_cached_relation(this) -%}
  {%- set target_relation = this.incorporate(type='table') -%}
  {{ run_hooks(pre_hooks, inside_transaction=False) }}
  {{ run_hooks(pre_hooks, inside_transaction=True) }}

  {% if existing is not none and existing.is_table and language == 'sql' and same_shape_for_replace(existing, compiled_code) %}
    {% call statement('main', auto_begin=False) -%}
      begin transaction;
      delete from {{ existing }};
      insert into {{ existing }}
      {{ compiled_code }}
      ;
      commit;
    {%- endcall %}
  {% else %}
    {%- set intermediate = make_intermediate_relation(target_relation) -%}
    {%- set backup = make_backup_relation(target_relation, 'table' if existing is none else existing.type) -%}
    {{ drop_relation_if_exists(load_cached_relation(intermediate)) }}
    {{ drop_relation_if_exists(load_cached_relation(backup)) }}
    {% if language == 'python' %}
      {# a Python model writes its own table; it is never replaced in place #}
      {% call statement('main', language=language) -%}
        {{- create_table_as(False, intermediate, compiled_code, language) }}
      {%- endcall %}
    {% else %}
      {% call statement('main') -%}
        create table {{ intermediate }}
        with ('write.delete.mode' = 'copy-on-write', 'write.update.mode' = 'copy-on-write')
        as ({{ compiled_code }}
        );
      {%- endcall %}
    {% endif %}
    {% if existing is not none %}
      {{ adapter.rename_relation(existing, backup) }}
    {% endif %}
    {{ adapter.rename_relation(intermediate, target_relation) }}
    {{ adapter.commit() }}
    {{ drop_relation_if_exists(backup) }}
  {% endif %}

  {{ run_hooks(post_hooks, inside_transaction=True) }}
  {% do persist_docs(target_relation, model) %}
  {{ adapter.commit() }}
  {{ run_hooks(post_hooks, inside_transaction=False) }}
  {{ return({'relations': [target_relation]}) }}
{% endmaterialization %}

{# Whether the new rows fit the table as it is: the same columns, in order, with the same types, and deletes that
   rewrite files (copy-on-write). #}
{% macro same_shape_for_replace(relation, compiled_code) %}
  {%- if not execute -%}{{ return(false) }}{%- endif -%}
  {%- set mode = run_query("select value from iceberg_table_properties(" ~ relation ~ ") where key = 'write.delete.mode'") -%}
  {%- if mode.rows | length == 0 or mode.rows[0][0] != 'copy-on-write' -%}{{ return(false) }}{%- endif -%}
  {%- set old = [] -%}
  {%- for row in run_query("describe " ~ relation).rows -%}{%- do old.append([row[0], row[1]]) -%}{%- endfor -%}
  {%- set new = [] -%}
  {%- for row in run_query("describe select * from (" ~ compiled_code ~ "\n)").rows -%}{%- do new.append([row[0], row[1]]) -%}{%- endfor -%}
  {{ return(old == new) }}
{% endmacro %}
