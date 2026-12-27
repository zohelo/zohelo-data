{# The `incremental` materialization of dbt-duckdb for the tables of the store, with one change: the new rows are first
   made as a copy in the memory of DuckDB, and the rules before_replace__… (macros/rules/operations/before_replace.sql)
   are asked about them before anything in the store changes. The copy holds the new rows only, or all rows when the
   table is built for the first time or anew as a whole (--full-refresh, config full_refresh). The strategy macros
   (macros/poc_incremental.sql) get the copy as `temp_relation`. #}
{% materialization incremental, adapter="duckdb", supported_languages=['sql', 'python'] %}
  {%- set existing = load_cached_relation(this) -%}
  {%- set target_relation = this.incorporate(type='table') -%}
  {%- set copy = local_copy_of(this) -%}
  {%- set whole = existing is none or existing.is_view or should_full_refresh() -%}
  {%- set on_schema_change = incremental_validate_on_schema_change(config.get('on_schema_change'), default='ignore') -%}
  {# looked up first, so that a wrong name fails the first build too #}
  {%- set strategy = adapter.get_incremental_strategy_macro(context, config.get('incremental_strategy') or 'default') -%}
  {{ run_hooks(pre_hooks, inside_transaction=False) }}
  {{ run_hooks(pre_hooks, inside_transaction=True) }}

  {{ drop_relation_if_exists(copy) }}
  {% call statement('make_copy', language=model['language']) -%}
    {{- create_table_as(False, copy, compiled_code, model['language']) }}
  {%- endcall %}
  {% do before_replace(target_relation, copy) %}

  {% if whole %}
    {%- set made = target_relation if existing is none else make_intermediate_relation(target_relation) -%}
    {%- set backup = make_backup_relation(target_relation, 'table' if existing is none else existing.type) -%}
    {% if existing is not none %}{{ drop_relation_if_exists(load_cached_relation(made)) }}{% endif %}
    {{ drop_relation_if_exists(load_cached_relation(backup)) }}
    {% call statement('main') -%}
      {{- create_table_as(
          False, made, 'select * from ' ~ copy,
          partitioned_by=duckdb__get_partitioned_by(target_relation, false),
          sorted_by=duckdb__get_sorted_by(target_relation, false)
      ) }}
    {%- endcall %}
    {% if existing is not none %}
      {{ adapter.rename_relation(existing, backup) }}
      {{ adapter.rename_relation(made, target_relation) }}
    {% endif %}
  {% else %}
    {%- set columns = process_schema_changes(on_schema_change, copy, existing)
        or adapter.get_columns_in_relation(existing) -%}
    {% call statement('main') -%}
      {{- strategy({
          'target_relation': target_relation,
          'temp_relation': copy,
          'unique_key': config.get('unique_key'),
          'dest_columns': columns,
          'incremental_predicates': config.get('predicates') or config.get('incremental_predicates')
      }) }}
    {%- endcall %}
  {% endif %}

  {% do persist_docs(target_relation, model) %}
  {{ run_hooks(post_hooks, inside_transaction=True) }}
  {{ adapter.commit() }}
  {% if whole %}{{ drop_relation_if_exists(backup) }}{% endif %}
  {{ drop_relation_if_exists(copy) }}
  {{ run_hooks(post_hooks, inside_transaction=False) }}
  {{ return({'relations': [target_relation]}) }}
{% endmaterialization %}
