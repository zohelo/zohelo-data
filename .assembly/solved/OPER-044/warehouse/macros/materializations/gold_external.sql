{# The materialization of a Gold table that dbt never writes (Gold redesign P4, #3665 choice 8; spike P4 PR 3): a
   subject fact gold.fact_<subject_area>_<frequency>, whose per-block files only warehouse/observations.py (feed rule:)
   and warehouse/facts.py (feed curated:) write. It checks and returns: the properties declare meta table_type fact,
   grain and fact_type (D55); the relation exists; it holds exactly the columns of the properties file, each of the
   declared data type. Then one read-only statement runs, so tests, docs, lineage and the semantic layer treat the
   model as any other. A missing table or a column that differs fails the node; nothing is created, replaced or
   dropped. warehouse/changed.py never selects or records such a model (the scheduled build leaves it alone).
   The columns loaded_at (date) and common_value (double) are accepted whether the table has them or not, although
   the properties file does not name them (FACTS-005, FACTS-006). Kept out of the sqlfluff templater
   (pyproject.toml exclude_macros_from_path): its jinja does not know the tag. #}
{% materialization gold_external, adapter='duckdb' %}
    {%- set meta = config.get('meta') or {} -%}
    {%- if meta.get('table_type') != 'fact' or not meta.get('grain') or not meta.get('fact_type') -%}
        {{ exceptions.raise_compiler_error("gold_external " ~ this ~ ": its properties declare no meta table_type fact, grain and fact_type") }}
    {%- endif -%}
    {%- set existing = adapter.get_relation(database=this.database, schema=this.schema, identifier=this.identifier) -%}
    {%- if existing is none -%}
        {{ exceptions.raise_compiler_error("gold_external " ~ this ~ ": the table does not exist (warehouse/observations.py and warehouse/facts.py write it; dbt never creates it)") }}
    {%- endif -%}
    {%- set held = {} -%}
    {%- for column in adapter.get_columns_in_relation(existing) -%}
        {%- do held.update({column.name | lower: column.dtype | lower}) -%}
    {%- endfor -%}
    {%- set problems = [] -%}
    {%- for name, column in model['columns'].items() -%}
        {%- if name | lower not in held -%}
            {%- do problems.append(name ~ ': not in the table') -%}
        {%- elif column.get('data_type') and (column['data_type'] | lower) != held[name | lower] -%}
            {%- do problems.append(name ~ ': ' ~ held[name | lower] ~ ', declared ' ~ column['data_type']) -%}
        {%- endif -%}
    {%- endfor -%}
    {%- set declared = model['columns'].keys() | map('lower') | list -%}
    {%- set agreed = {'loaded_at': 'date', 'common_value': 'double'} -%}
    {%- for name in held if name not in declared and held[name] != agreed.get(name) -%}
        {%- do problems.append(name ~ ': in the table, not in the properties file') -%}
    {%- endfor -%}
    {%- if problems -%}
        {{ exceptions.raise_compiler_error("gold_external " ~ this ~ ": " ~ problems | join('; ')) }}
    {%- endif -%}
    {%- call statement('main') -%}
        select count(*) as columns_checked from (describe {{ existing }})
    {%- endcall -%}
    {{ return({'relations': [existing]}) }}
{% endmaterialization %}
